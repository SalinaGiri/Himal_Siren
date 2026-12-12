"""`make train`: LightGBM regressors (t+1..t+3), quantile models with split-conformal calibration,
an exceedance classifier, and leave-one-basin-out (LOBO) refits.

Model selection uses the validation split only (early stopping, conformal calibration). The test
period and the held-out basin are only ever predicted, never used to fit or tune.
Predictions go to data/processed/predictions.parquet and predictions_lobo.parquet.
"""

from __future__ import annotations

import json

import lightgbm as lgb
import numpy as np
import pandas as pd

from himal_siren import config as C
from himal_siren.features.build import HORIZONS
from himal_siren.models import common as M



def _fit(X, y, Xv, yv, objective="regression", **extra):
    params = dict(M.LGB_PARAMS, objective=objective, **extra)
    cls = lgb.LGBMClassifier if objective == "binary" else lgb.LGBMRegressor
    model = cls(**params)
    model.fit(X, y, eval_set=[(Xv, yv)], callbacks=[lgb.early_stopping(50, verbose=False)])
    return model


def fit_all(df: pd.DataFrame, feats: list[str], train_m: pd.Series, val_m: pd.Series, quantiles: bool = True):
    """Fit point, quantile and classifier models. Returns dict of models and conformal offsets."""
    out = {"point": {}, "quantile": {}, "conformal_qhat": {}}
    for h in HORIZONS:
        t = f"y_qs_t{h}"
        tm, vm = train_m & df[t].notna(), val_m & df[t].notna()
        X, Xv = df.loc[tm, feats], df.loc[vm, feats]
        y, yv = np.log1p(df.loc[tm, t]), np.log1p(df.loc[vm, t])
        out["point"][h] = _fit(X, y, Xv, yv)
        if quantiles:
            qm = {}
            for a in M.QUANTILES:
                qm[a] = _fit(X, y, Xv, yv, objective="quantile", alpha=a)
            out["quantile"][h] = qm
            # split-conformal (CQR) on validation, in log space
            lo, hi = qm[M.QUANTILES[0]].predict(Xv), qm[M.QUANTILES[-1]].predict(Xv)
            lo, hi = np.minimum(lo, hi), np.maximum(lo, hi)
            scores = np.maximum(lo - yv.values, yv.values - hi)
            n = len(scores)
            level = min(1.0, np.ceil((n + 1) * M.NOMINAL_COVERAGE) / n)
            out["conformal_qhat"][h] = float(np.quantile(scores, level, method="higher"))
    cm, cv = train_m & df.y_exceed_1_3d.notna(), val_m & df.y_exceed_1_3d.notna()
    out["classifier"] = _fit(df.loc[cm, feats], df.loc[cm, "y_exceed_1_3d"],
                             df.loc[cv, feats], df.loc[cv, "y_exceed_1_3d"], objective="binary")
    return out


def predict_all(models: dict, df: pd.DataFrame, feats: list[str], rows: pd.Series) -> pd.DataFrame:
    X = df.loc[rows, feats]
    scale = 10 ** df.loc[rows, "log_scale"]
    p = pd.DataFrame({"basin_id": df.loc[rows, "basin_id"], "date": df.loc[rows, "date"],
                      "split": df.loc[rows, "split"]}, index=X.index)
    for h in HORIZONS:
        p[f"pred_q_t{h}"] = np.expm1(models["point"][h].predict(X)) * scale
        if h in models["quantile"]:
            q = {a: models["quantile"][h][a].predict(X) for a in M.QUANTILES}
            lo, hi = np.minimum(q[0.1], q[0.9]), np.maximum(q[0.1], q[0.9])
            qhat = models["conformal_qhat"][h]
            p[f"q50_t{h}"] = np.expm1(q[0.5]) * scale
            p[f"lo_raw_t{h}"] = np.expm1(lo) * scale
            p[f"hi_raw_t{h}"] = np.expm1(hi) * scale
            p[f"lo_t{h}"] = np.expm1(lo - qhat).clip(min=0) * scale
            p[f"hi_t{h}"] = np.expm1(hi + qhat) * scale
    p["prob_exceed"] = models["classifier"].predict_proba(X)[:, 1]
    return p


def main() -> None:
    C.set_seeds()
    df = M.load_features()
    feats = M.features(df)
    train_m, val_m = M.mask(df, "train"), M.mask(df, "val")
    eval_rows = df.split.isin(["val", "test"])

    models = fit_all(df, feats, train_m, val_m)
    preds = predict_all(models, df, feats, eval_rows)
    preds.to_parquet(C.PROCESSED / "predictions.parquet")
    MODELS_DIR = C.RESULTS / "models"
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    models["classifier"].booster_.save_model(str(MODELS_DIR / "classifier.txt"))
    for h in HORIZONS:
        models["point"][h].booster_.save_model(str(MODELS_DIR / f"point_t{h}.txt"))
    info = {
        "features": feats,
        "n_train_rows": int(train_m.sum()), "n_val_rows": int(val_m.sum()),
        "best_iterations": {
            "classifier": int(models["classifier"].best_iteration_ or M.LGB_PARAMS["n_estimators"]),
            **{f"point_t{h}": int(models["point"][h].best_iteration_ or 0) for h in HORIZONS},
        },
        "conformal_qhat_log_space": {str(h): v for h, v in models["conformal_qhat"].items()},
        "nominal_coverage": M.NOMINAL_COVERAGE,
        "lgb_params": M.LGB_PARAMS,
    }

    # leave-one-basin-out: train on the other basins (train split, early stopping on their val),
    # predict the held-out basin's val and test periods
    lobo = []
    for bid in sorted(df.basin_id.unique()):
        others = df.basin_id != bid
        mdl = fit_all(df, feats, train_m & others, val_m & others, quantiles=False)
        lobo.append(predict_all(mdl, df, feats, eval_rows & ~others))
        print(f"LOBO {bid} done")
    pd.concat(lobo).to_parquet(C.PROCESSED / "predictions_lobo.parquet")
    info["lobo_basins"] = sorted(df.basin_id.unique())
    (C.RESULTS / "train_info.json").write_text(json.dumps(info, indent=2, default=float))
    print("train done")


if __name__ == "__main__":
    main()
