# Models

Face detection uses the YuNet model file
`face_detection_yunet_2023mar.onnx` (OpenCV Zoo, ~228 KB) placed in this
folder. The binary is not committed; download it from the OpenCV Zoo
face_detection_yunet model page and save it here with that exact name.
Without it, `senses.py` falls back to OpenCV Haar if available, otherwise
the faces gate stays false.
