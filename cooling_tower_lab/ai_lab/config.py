"""Shared sizes, feature lists and defaults for the AI module (no torch import)."""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent
CKPT_DIR = ROOT / "checkpoints"
DATA_DIR = ROOT / "data"

# --- inspection image
IMG = 64                                   # square RGB inspection frame
SEG_CLASSES = ["background", "fan", "fill", "drift eliminator", "basin", "defect"]
COMPONENTS = ["fan", "fill", "drift", "basin"]          # health indices, 1 = as new, 0 = failed
COMPONENT_LABELS = {"fan": "Fan", "fill": "Fill", "drift": "Drift eliminator", "basin": "Basin"}
GRID = 8                                   # YOLO-style head: GRID x GRID cells

# --- sensor time series (one step = 1 hour)
T_HIST = 48                                # hours of history the model sees
HORIZON = 12                               # hours forecast
SENSORS = ["Tdb", "RH", "Twb", "Thot", "Tout", "L", "fan_speed", "P_fan", "P_pump", "m_evap", "vibration", "dP_fill"]
EXOG = ["Tdb", "RH", "Twb", "Thot", "L", "fan_speed"]   # known/assumed future inputs (the scenario)
TARGETS = ["Tout", "effectiveness", "approach", "Q_reject", "energy", "degradation"]
TARGET_LABELS = {"Tout": "Cold-water temperature [C]", "effectiveness": "Cooling effectiveness [-]",
                 "approach": "Approach [K]", "Q_reject": "Heat rejection [MW]", "energy": "Energy use [kW]",
                 "degradation": "Equipment degradation [-]"}

# --- plant constants used by the synthetic generator and the physics loss
CPW = 4.186                               # kJ/kg-K
P_ATM = 101.325                           # kPa
G_DESIGN = 187.5                          # kg/s dry air at fan_speed = 1 and a healthy fan
P_FAN_REF = 120.0                         # kW at G_DESIGN (engine.Params)
PUMP_HEAD, PUMP_ETA, GRAV = 20.0, 0.70, 9.81
KAVL_DESIGN = 2.1
RUL_THRESHOLD = 0.5                       # health below this = maintenance required
ANOMALY_HEALTH = 0.75                     # an episode counts as anomalous if any health is below this
