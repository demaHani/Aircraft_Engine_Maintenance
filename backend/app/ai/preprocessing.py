
import numpy as np
import pandas as pd


def add_regime(df):
    df = df.copy()

    setting1 = df["setting_1"].round(0).astype(int).astype(str)
    setting2 = df["setting_2"].round(2).astype(str)

    df["regime"] = (
        df["subset"] + "|" + setting1 + "_" + setting2
    )

    return df


def normalize_sensors(df, normalizer, sensor_cols):
    df = df.copy()

    mean = normalizer["regime_mean"].reindex(
        df["regime"]
    ).values

    std = normalizer["regime_std"].reindex(
        df["regime"]
    ).values

    subset_mean = normalizer["subset_mean"].reindex(
        df["subset"]
    ).values

    subset_std = normalizer["subset_std"].reindex(
        df["subset"]
    ).values

    mean = np.where(np.isnan(mean), subset_mean, mean)
    std = np.where(np.isnan(std), subset_std, std)

    df[sensor_cols] = np.nan_to_num(
        (df[sensor_cols].values - mean) / std,
        nan=0.0
    )

    return df


def create_time_features(
    df,
    sensor_cols,
    windows,
    start_cycles
):
    df = df.copy()

    engines = df.groupby("engine_id")

    new_features = {}

    for sensor in sensor_cols:

        for window in windows:

            rolling = engines[sensor].rolling(
                window,
                min_periods=1
            )

            new_features[f"{sensor}_mean{window}"] = (
                rolling.mean()
                .reset_index(level=0, drop=True)
            )

            new_features[f"{sensor}_std{window}"] = (
                rolling.std()
                .reset_index(level=0, drop=True)
                .fillna(0)
            )

            change = (
                df[sensor] -
                engines[sensor].shift(window - 1)
            )

            first_value = engines[sensor].transform("first")

            new_features[f"{sensor}_delta{window}"] = (
                change.fillna(df[sensor] - first_value)
            )

        start_mean = engines[sensor].transform(
            lambda x: (
                x.expanding()
                .mean()
                .where(np.arange(len(x)) < start_cycles)
                .ffill()
            )
        )

        new_features[f"{sensor}_vs_start"] = (
            df[sensor] - start_mean
        )

        new_features[f"{sensor}_mean5"] = (
            engines[sensor]
            .rolling(5, min_periods=1)
            .mean()
            .reset_index(level=0, drop=True)
        )

    df = pd.concat(
        [df, pd.DataFrame(new_features)],
        axis=1
    )

    return df


def build_rul_features(df, artifact):
    df = df.copy()

    required_columns = (
        ["subset", "unit", "cycle",
         "setting_1", "setting_2", "setting_3"]
        + [f"sensor_{i}" for i in range(1, 22)]
    )

    missing = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Missing required columns: {missing}"
        )

    df = df.sort_values(
        ["subset", "unit", "cycle"]
    ).reset_index(drop=True)

    df["engine_id"] = (
        df["subset"].astype(str)
        + "_"
        + df["unit"].astype(str)
    )

    df = add_regime(df)

    sensor_cols = [
        f"sensor_{i}"
        for i in artifact["selected_sensors"]
    ]

    df = normalize_sensors(
        df,
        artifact["normalizer"],
        sensor_cols
    )

    df = create_time_features(
        df,
        sensor_cols,
        artifact["windows"],
        artifact["start_cycles"]
    )

    for subset in ["FD001", "FD002", "FD003", "FD004"]:
        df[f"is_{subset}"] = (
            df["subset"] == subset
        ).astype(int)

    latest = (
        df.groupby("engine_id", sort=False)
        .tail(1)
        .reset_index(drop=True)
    )

    X = latest[artifact["feature_columns"]].copy()

    return latest, X
