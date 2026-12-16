"""Hybrid AI module for the Cooling Tower Lab.

Visual inspection (CNN segmentation + YOLO-style grid head + Vision Transformer), temporal sensor encoding
(GRU or Temporal Transformer), multimodal cross-attention fusion, physics-informed training loss, FastAPI serving
and a Three.js sync payload.

All training data is SYNTHETIC: operating histories come from the thermodynamic engine (engine.py) with simulated
component degradation, and inspection images are procedurally rendered. No real plant images or sensor logs are used.

The numpy-only parts (config, synth, physics_np) import without PyTorch; models, training and inference need torch.
"""
