"""NEXUS figures, generation 2 (Quality Phase 1): natural proportions, skinned meshes, real joints.

Everything here is pure Python + numpy (no Blender): geometry, skeleton, skinning, gait, gestures and face
animation. Blender (nexus3d/blender/hy_mensch.py) only creates objects from the generated meshes and writes the
deformed vertex positions every frame, so every render job gets identical results and the motion can be measured
in tests (foot sliding, ground contact, smoothness) without rendering.

Axes as in hy_figur: figure front = -Y, the figure's right side = -X, Z up, metres, origin on the ground.
"""
