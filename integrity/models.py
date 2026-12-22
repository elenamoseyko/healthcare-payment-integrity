"""Use identical rows, chronological cutoffs and tie handling for all methods."""

import numpy as np
from sklearn.ensemble import IsolationForest
from xgboost import XGBClassifier

METHODS = ("rules", "xgboost", "isolation")


def fit_and_score(x_train, y_train, x_eval, rules, seed):
    y = np.asarray(y_train, dtype=int)
    if set(y) != {0, 1}:
        raise ValueError("Both target classes are required")
    model = XGBClassifier(
        n_estimators=130,
        max_depth=4,
        min_child_weight=8,
        learning_rate=0.08,
        subsample=0.85,
        colsample_bytree=0.9,
        tree_method="hist",
        n_jobs=2,
        scale_pos_weight=float(np.sqrt((1 - y.mean()) / y.mean())),
        random_state=seed,
        eval_metric="logloss",
    )
    model.fit(x_train, y)
    forest = IsolationForest(
        n_estimators=120,
        max_samples=min(512, len(x_train)),
        n_jobs=2,
        random_state=seed,
    )
    forest.fit(x_train)  # Includes contamination. No oracle-clean subset.
    scores = {
        "rules": np.asarray(rules),
        "xgboost": model.predict_proba(x_eval)[:, 1],
        "isolation": -forest.score_samples(x_eval),
    }
    if any(len(v) != len(x_eval) or not np.isfinite(v).all() for v in scores.values()):
        raise ValueError("Incomplete or nonfinite predictions")
    return scores, model
