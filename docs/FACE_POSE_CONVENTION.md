# Face Pose & Mirroring Convention (`docs/FACE_POSE_CONVENTION.md`)

## 1. Camera Mirroring Policy
- **Visual Preview:** The `<video>` element in `FaceChallenge.tsx` applies CSS `transform: scaleX(-1)` so the user sees a natural mirror-like preview.
- **Captured Frames Sent to Server:** The hidden `<canvas>` captures **unmirrored** raw camera frames (`ctx.drawImage(video, 0, 0)` without horizontal flip).
- **Server-Side Sign Convention:** All MediaPipe `FaceLandmarker` (`output_facial_transformation_matrixes=True`) calculations run on **unmirrored** frames.

## 2. Yaw / Pitch / Roll Extraction & Sign Convention
From `results.facial_transformation_matrixes[0]` (4×4 matrix `M`), the 3×3 rotation submatrix `R = M[:3, :3]` is decomposed into Euler angles (degrees):
- `yaw = degrees(atan2(R[0, 2], R[2, 2]))`
- `pitch = degrees(atan2(-R[1, 2], sqrt(R[1, 0]^2 + R[1, 1]^2)))`
- `roll = degrees(atan2(R[1, 0], R[0, 0]))`

In MediaPipe's unmirrored canonical face space:
- **User turns their head to their LEFT:** Their nose points toward the right side of the unmirrored camera image, producing **positive yaw** (`+20° <= yaw <= +45°`).
- **User turns their head to their RIGHT:** Their nose points toward the left side of the unmirrored camera image, producing **negative yaw** (`-45° <= yaw <= -20°`).
- **User looks straight ahead (Center):** `|yaw| <= 15°`.
- **Extreme / Unreliable Turn:** `|yaw| > 60°` is rejected immediately as `"unreliable"`.
- **Deadzone / Transition:** `15° < |yaw| < 20°` or `45° < |yaw| <= 60°` is classified as `"ambiguous"` so live feedback can guide the user into the `[20°, 45°]` target band.
