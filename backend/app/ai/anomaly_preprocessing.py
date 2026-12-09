
import numpy as np
import pandas as pd


def build_anomaly_features(df, artifact):
    df = df.copy()

    required = (
        ["subset", "unit", "cycle", "setting_1", "setting_2"]
        + [f"sensor_{i}" for i in range(1, 22)]
    )

    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {missing}")

    df = df.sort_values(
        ["subset", "unit", "cycle"]
    ).reset_index(drop=True)

    df["engine_id"] = (
        df["subset"].astype(str)
        + "_"
        + df["unit"].astype(str)
    )

    s1 = df["setting_1"].round(0).astype(int).astype(str)
    s2 = df["setting_2"].round(2)
    s2 = s2.mask(s2 == 0, 0.0).astype(str)

    df["regime"] = df["subset"] + "_" + s1 + "_" + s2

    latest = (
        df.groupby("engine_id", sort=False)
        .tail(1)
        .copy()
    )

    feature_matrices = {}

    for subset, model in artifact["models"].items():
        part = latest[latest["subset"] == subset].copy()

        if part.empty:
            continue

        norm = artifact["normalizers"][subset]
        selected = artifact["selected_features"][subset]

        X = pd.DataFrame(index=part.index)

        for feature in selected:
            sensor = feature.removesuffix("_norm")

            means = norm[(sensor, "mean")].reindex(
                part["regime"]
            ).to_numpy()

            stds = norm[(sensor, "std")].reindex(
                part["regime"]
            ).to_numpy()

            stds = np.where(
                np.isnan(stds) | (stds == 0),
                1.0,
                stds
            )

            X[feature] = (
                part[sensor].to_numpy() - means
            ) / stds

        if X.isna().any().any():
            raise ValueError(
                f"Missing normalized values in {subset}"
            )

        feature_matrices[subset] = (part, X)

    return feature_matrices


def predict_anomalies(df, artifact):
    feature_matrices = build_anomaly_features(
        df, artifact
    )

    results = []

    for subset, (part, X) in feature_matrices.items():
        model = artifact["models"][subset]
        threshold = artifact["thresholds"][subset]

        scores = -model.score_samples(X)
        flags = (scores >= threshold).astype(int)

        result = part[
            ["engine_id", "subset", "unit", "cycle"]
        ].copy()

        result["anomaly_score_raw"] = scores
        result["anomaly_flag"] = flags

        results.append(result)

    if not results:
        raise ValueError("No valid engines found")

    return pd.concat(
        results, ignore_index=True
    )
