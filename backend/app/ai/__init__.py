# Makes the ai folder a package. Wraps the AI team's trained models so the rest of the backend can call them simply.
# preprocessing.py and anomaly_preprocessing.py are the AI team's unchanged code; tests/test_ai_parity.py checks their results.
#
# What the AI team's preprocessing does, in engine terms (domain/sensors.py explains every column):
# 1. Flight condition. Each row gets a key built from its subset, its altitude rounded to whole thousands of feet and
#    its Mach number rounded to 2 decimals, e.g. "FD002|42_0.84". TRA is not needed: in the NASA data, altitude and
#    Mach alone tell the six flight conditions apart. (Internal names: altitude = setting_1, Mach = setting_2.)
# 2. Normalisation. Each sensor reading becomes (reading - normal value) / normal spread, with the mean and standard
#    deviation the AI team measured in that flight condition on NASA's training engines. This removes the flight
#    condition's effect: what is left, in standard deviations (sigma), is how unusual the reading is for that condition.
#    A flight condition the training data never contained cannot be normalised properly (the RUL code falls back to
#    the subset's overall values, the anomaly code refuses the engine), so uploads must use the NASA data's units.
# 3. History features for the RUL model. For the 14 sensors that move as an engine wears (T24, T30, T50, P30, Nf, Nc,
#    Ps30, phi, NRf, NRc, BPR, htBleed, W31, W32) it computes 10- and 30-cycle averages, spreads and changes, a 5-cycle
#    average and the change since the engine's first 20 cycles: 112 features, plus the cycle count and four subset
#    flags, 117 in all. The other seven sensors (T2, P2, P15, epr, farB, Nf_dmd, PCNfR_dmd) are fixed mainly by the
#    flight condition and the engine control, carry little wear information, and are left out.
# 4. Prediction. XGBoost predicts the remaining useful life (RUL), in flight cycles, from the newest cycle's features.
#    The Isolation Forest of the engine's subset scores how unusual the newest cycle's normalised readings are.
# The settings themselves are never model inputs: they only decide which flight condition a reading is compared in.
