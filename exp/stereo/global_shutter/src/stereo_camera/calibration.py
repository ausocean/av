"""OpenCV stereo geometry. Physical distances are millimetres throughout."""

import math


def vision():
    """Load optional laptop-only dependencies without breaking basic preview."""
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise ValueError(
            "Calibration needs the local vision extra: pip install -e '.[vision]'"
        ) from exc
    return cv2, np


DEFAULT_SETUP = {
    "baseline_mm": 100,
    "board_columns": 13,
    "board_rows": 9,
    "square_mm": 40,
    "known_dimension_mm": 300,
    "test_distance_mm": 2000,
    "medium": "air",
    "port_layout": "shared",
    "port_material": "clear acrylic",
    "port_thickness_mm": 5,
    "left_port_distance_mm": 5,
    "right_port_distance_mm": 5,
    "training_goal": 20,
    "processing_width": 960,
    "num_disparities": 128,
    "block_size": 5,
    "reverse_right": False,
    "notes": "",
}


def validate_setup(supplied):
    """Reject unknown/nonfinite settings and return explicit, editable defaults."""
    if not isinstance(supplied, dict) or supplied.keys() - DEFAULT_SETUP.keys():
        raise ValueError("Unknown or invalid wizard settings")
    setup = DEFAULT_SETUP | supplied
    if setup["port_layout"] not in ("none", "shared", "separate"):
        raise ValueError("Unknown port layout")
    port_fields = (
        "port_material",
        "port_thickness_mm",
        "left_port_distance_mm",
        "right_port_distance_mm",
    )
    if setup["port_layout"] == "none":
        for key in port_fields:
            setup[key] = None
    for key, low, high in (
        ("baseline_mm", 1, 2000),
        ("board_columns", 3, 40),
        ("board_rows", 3, 40),
        ("square_mm", 0.1, 1000),
        ("known_dimension_mm", 0.1, 100000),
        ("test_distance_mm", 1, 100000),
        ("port_thickness_mm", 0.1, 100),
        ("left_port_distance_mm", 0.01, 1000),
        ("right_port_distance_mm", 0.01, 1000),
        ("training_goal", 8, 80),
        ("processing_width", 320, 1456),
        ("num_disparities", 16, 256),
        ("block_size", 3, 15),
    ):
        if setup["port_layout"] == "none" and key in port_fields:
            continue
        value = setup[key]
        if isinstance(value, bool) or not isinstance(value, (float, int)):
            raise ValueError(f"{key} must be numeric")
        if not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f"{key} must be between {low} and {high}")
    for key in (
        "board_columns",
        "board_rows",
        "training_goal",
        "processing_width",
        "num_disparities",
        "block_size",
    ):
        if int(setup[key]) != setup[key]:
            raise ValueError(f"{key} must be an integer")
        setup[key] = int(setup[key])
    if setup["num_disparities"] % 16 or setup["block_size"] % 2 != 1:
        raise ValueError("Disparities must be a multiple of 16; block size must be odd")
    if setup["medium"] not in ("air", "freshwater", "saltwater"):
        raise ValueError("Unknown medium")
    if type(setup["reverse_right"]) is not bool:
        raise ValueError("reverse_right must be a boolean")
    for key in ("port_material", "notes"):
        if key == "port_material" and setup["port_layout"] == "none":
            continue
        if not isinstance(setup[key], str) or len(setup[key]) > 4000:
            raise ValueError(f"Invalid {key}")
    return setup


def object_points(setup):
    _, np = vision()
    points = np.zeros((setup["board_columns"] * setup["board_rows"], 3), np.float32)
    points[:, :2] = np.mgrid[: setup["board_columns"], : setup["board_rows"]].T.reshape(-1, 2)
    return points * setup["square_mm"]


def decode(data):
    cv, np = vision()
    image = cv.imdecode(np.frombuffer(data, np.uint8), cv.IMREAD_COLOR)
    if image is None:
        raise ValueError("Could not decode camera JPEG")
    return image


def jpeg(image):
    cv, _ = vision()
    ok, encoded = cv.imencode(".jpg", image, [cv.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise ValueError("Could not encode result image")
    return encoded.tobytes()


def detect(image, setup, right=False):
    cv, np = vision()
    shape = (setup["board_columns"], setup["board_rows"])
    gray = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
    found, corners = cv.findChessboardCornersSB(gray, shape, cv.CALIB_CB_NORMALIZE_IMAGE)
    if not found:
        raise ValueError(f"All {shape[0]} × {shape[1]} inner corners must be visible and sharp")
    # OpenCV versions differ between N×2 and N×1×2 for SB output. Keep one
    # representation for drawing, origin labels, storage and calibration.
    corners = np.asarray(corners, dtype=np.float32).reshape(-1, 1, 2)
    if right and setup["reverse_right"]:
        corners = corners[::-1].copy()
    return corners


def pose_descriptor(corners, size, setup):
    """Image-space coverage only: no invented metric distance or orientation."""
    cv, np = vision()
    grid = corners.reshape(setup["board_rows"], setup["board_columns"], 2)
    quad = np.float32([grid[0, 0], grid[0, -1], grid[-1, -1], grid[-1, 0]])
    width, height = size
    area = abs(cv.contourArea(quad)) / (width * height)
    edges = np.linalg.norm(quad - np.roll(quad, -1, axis=0), axis=1)
    skew = max(
        abs(math.log(max(edges[0], 1) / max(edges[2], 1))),
        abs(math.log(max(edges[1], 1) / max(edges[3], 1))),
    )
    direction = quad[1] - quad[0]
    angle = math.degrees(math.atan2(float(direction[1]), float(direction[0]))) % 180
    angle = min(angle, 180 - angle)
    return [
        float(quad[:, 0].mean() / width),
        float(quad[:, 1].mean() / height),
        math.sqrt(area),
        float(skew),
        angle,
    ]


def coverage(descriptors):
    """Advisory ROS-style spans, computed only from training samples."""
    _, np = vision()
    names = ("Horizontal", "Vertical", "Size / distance proxy", "Perspective tilt", "Roll")
    goals = (0.5, 0.5, 0.35, 0.35, 35)
    values = np.asarray(descriptors) if descriptors else np.zeros((1, 5))
    spans = np.ptp(values, axis=0)
    return [
        {
            "label": name,
            "percent": round(min(100, float(span / goal * 100))),
            "span": round(float(span), 3),
        }
        for name, span, goal in zip(names, spans, goals, strict=True)
    ]


def align_corner_order(left, right, columns, *, flip_right=False):
    """Resolve a 180-degree board-index ambiguity for this near-parallel rig.

    Compare image-space row and column directions, not fitted validation error.
    Raw detections remain unchanged. This assumes both cameras view the same
    board face with less than 90 degrees of relative image rotation. A manual
    flip selects the opposite right origin from the automatic result.
    """
    _, np = vision()
    left, right = np.asarray(left), np.asarray(right)
    scores = [float(np.dot((left[index] - left[0]).ravel(),
                           (right[index] - right[0]).ravel()))
              for index in (columns - 1, len(left) - columns)]
    reverse = all(score < 0 for score in scores) != flip_right
    return left, right[::-1].copy() if reverse else right, reverse


def fit_stereo(pairs, setup, size, *, flip_right_origins=None):
    """Fit training data only. Nominal baseline is a check, never forced scale."""
    cv, np = vision()
    if flip_right_origins is None:
        pairs = list(pairs)
        flip_right_origins = [False] * len(pairs)
    aligned = [
        align_corner_order(*pair, setup["board_columns"], flip_right=flip)
        for pair, flip in zip(pairs, flip_right_origins, strict=True)
    ]
    pairs = [(left, right) for left, right, _ in aligned]
    objects = [object_points(setup) for _ in pairs]
    left = [np.float32(p[0]) for p in pairs]
    right = [np.float32(p[1]) for p in pairs]
    rms_l, kl, dl, _, _ = cv.calibrateCamera(objects, left, size, None, None)
    rms_r, kr, dr, _, _ = cv.calibrateCamera(objects, right, size, None, None)
    rms, kl, dl, kr, dr, rotation, translation, _, _ = cv.stereoCalibrate(
        objects,
        left,
        right,
        kl,
        dl,
        kr,
        dr,
        size,
        flags=cv.CALIB_FIX_INTRINSIC,
        criteria=(cv.TERM_CRITERIA_EPS | cv.TERM_CRITERIA_COUNT, 100, 1e-7),
    )
    if not np.isfinite(rms) or not 1 <= np.linalg.norm(translation) <= 5000:
        raise ValueError("Stereo fit produced invalid geometry; inspect corner ordering and poses")
    model = rectification_model(kl, dl, kr, dr, size, rotation, translation)
    metrics = {
        "left_rms_px": float(rms_l),
        "right_rms_px": float(rms_r),
        "stereo_rms_px": float(rms),
        "fitted_baseline_mm": float(np.linalg.norm(translation)),
        "nominal_baseline_mm": setup["baseline_mm"],
        "corner_order_reversals": sum(reversed_order for _, _, reversed_order in aligned),
    }
    return model, metrics


def rectification_model(kl, dl, kr, dr, size, rotation, translation):
    """Build the same maps for a fresh fit and a portable calibration report."""
    cv, np = vision()
    rl, rr, pl, pr, q, roi_l, roi_r = cv.stereoRectify(
        kl,
        dl,
        kr,
        dr,
        size,
        rotation,
        translation,
        alpha=0,
    )
    if abs(pr[1, 3]) > abs(pr[0, 3]) or pr[0, 3] >= 0:
        raise ValueError(
            "Dense matching requires a horizontal rig with the right camera to the right"
        )
    model = dict(
        K1=kl,
        D1=dl,
        K2=kr,
        D2=dr,
        R=rotation,
        T=translation,
        R1=rl,
        R2=rr,
        P1=pl,
        P2=pr,
        Q=q,
        size=np.int32(size),
        roi1=np.int32(roi_l),
        roi2=np.int32(roi_r),
    )
    for number in (1, 2):
        model[f"map{number}x"], model[f"map{number}y"] = cv.initUndistortRectifyMap(
            model[f"K{number}"],
            model[f"D{number}"],
            model[f"R{number}"],
            model[f"P{number}"],
            size,
            cv.CV_32FC1,
        )
    return model


def imported_model(report):
    """Validate the matrices in an AusOcean calibration.json before allocating maps."""
    cv, np = vision()
    try:
        parameters = report["parameters"]
        size = tuple(parameters["size"])
        if (
            len(size) != 2
            or any(type(n) is not int for n in size)
            or not 320 <= size[0] <= 1456
            or not 240 <= size[1] <= 1088
        ):
            raise ValueError
        arrays = {}
        for key, shape in (
            ("K1", (3, 3)),
            ("K2", (3, 3)),
            ("R", (3, 3)),
            ("T", (3, 1)),
            ("D1", (1, 5)),
            ("D2", (1, 5)),
            ("P1", (3, 4)),
            ("P2", (3, 4)),
        ):
            value = np.asarray(parameters[key], dtype=np.float64)
            if key.startswith("D") and value.shape == (5, 1):
                value = value.T
            if value.shape != shape or not np.isfinite(value).all():
                raise ValueError
            arrays[key] = value
        if any(arrays[k][i, i] <= 0 for k in ("K1", "K2") for i in (0, 1)):
            raise ValueError
        rotation = arrays["R"]
        if (
            not np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-6)
            or np.linalg.det(rotation) < 0
            or not 1 <= np.linalg.norm(arrays["T"]) <= 5000
        ):
            raise ValueError
        model = rectification_model(
            arrays["K1"], arrays["D1"], arrays["K2"], arrays["D2"], size, rotation, arrays["T"]
        )
        if not all(np.allclose(model[k], arrays[k]) for k in ("P1", "P2")):
            raise ValueError
        if not all(np.isfinite(value).all() for value in model.values()):
            raise ValueError
        return model
    except (cv.error, KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Invalid or incompatible calibration.json geometry") from exc


def heldout_errors(model, pairs):
    cv, np = vision()
    errors, per_pair = [], []
    for left, right in pairs:
        points = [
            cv.undistortPoints(
                np.float32(c), model[f"K{i}"], model[f"D{i}"], R=model[f"R{i}"], P=model[f"P{i}"]
            )
            for i, c in enumerate((left, right), 1)
        ]
        e = np.abs(points[0][:, 0, 1] - points[1][:, 0, 1])
        errors.extend(e.tolist())
        per_pair.append(
            {
                "corners": len(e),
                "percent_le_5_px": float(np.mean(e <= 5) * 100),
                "max_px": float(e.max()),
            }
        )
    if len(pairs) < 3 or not errors:
        raise ValueError("Reserve at least three independent held-out pairs before fitting")
    e = np.array(errors)
    fraction = float(np.mean(e <= 5) * 100)
    return {
        "status": "PASS" if fraction >= 80 else "FAIL",
        "pairs": len(pairs),
        "corners": len(e),
        "percent_le_5_px": fraction,
        "mean_px": float(e.mean()),
        "median_px": float(np.median(e)),
        "max_px": float(e.max()),
        "per_pair": per_pair,
    }


def rectify(model, left, right):
    cv, _ = vision()
    size = tuple(int(x) for x in model["size"])
    if any(image.shape[1::-1] != size for image in (left, right)):
        raise ValueError("Image resolution does not match saved calibration")
    return tuple(
        cv.remap(image, model[f"map{i}x"], model[f"map{i}y"], cv.INTER_LINEAR)
        for i, image in enumerate((left, right), 1)
    )


def disparity_view(model, rectified, setup):
    """Return scaled rectified views, physical-unit projection matrices and disparity."""
    cv, np = vision()
    h, w = rectified[0].shape[:2]
    width = min(setup["processing_width"], w)
    height = round(h * width / w)
    images = tuple(cv.resize(image, (width, height)) for image in rectified)
    projections = tuple(model[key].copy() for key in ("P1", "P2"))
    for projection in projections:
        projection[0] *= width / w
        projection[1] *= height / h
    n = min(setup["num_disparities"], ((width // 2) // 16) * 16)
    block = setup["block_size"]
    options = dict(
        numDisparities=n,
        blockSize=block,
        P1=8 * block**2,
        P2=32 * block**2,
        uniquenessRatio=12,
        speckleWindowSize=60,
        speckleRange=2,
        disp12MaxDiff=1,
        mode=cv.STEREO_SGBM_MODE_SGBM_3WAY,
    )
    gray = [cv.cvtColor(image, cv.COLOR_BGR2GRAY) for image in images]
    disp = cv.StereoSGBM_create(minDisparity=0, **options).compute(*gray).astype(np.float32) / 16
    reverse = (
        cv.StereoSGBM_create(minDisparity=-n, **options)
        .compute(gray[1], gray[0])
        .astype(np.float32)
        / 16
    )
    yy, xx = np.indices(disp.shape)
    xr = np.rint(xx - disp).astype(int)
    valid = (disp > 0.5) & (disp < n - 1) & (xr >= 0) & (xr < width)
    sampled = reverse[yy, np.clip(xr, 0, width - 1)]
    valid &= np.abs(disp + sampled) <= 1.5
    for i, roi in enumerate((model["roi1"], model["roi2"])):
        rx, ry, rw, rh = roi
        xcoords = xx if i == 0 else xr
        valid &= (xcoords >= rx * width / w) & (xcoords < (rx + rw) * width / w)
        valid &= (yy >= ry * height / h) & (yy < (ry + rh) * height / h)
    disp[~valid] = np.nan
    colored = cv.applyColorMap(np.uint8(np.nan_to_num(disp) / n * 255), cv.COLORMAP_TURBO)
    colored[~valid] = 0
    return images, projections, disp, colored


def triangulate(projections, left, right):
    cv, np = vision()
    left_pixels = np.float64(left).reshape(-1, 2)
    right_pixels = np.float64(right).reshape(-1, 2)
    if (
        left_pixels.shape != right_pixels.shape
        or not np.isfinite([left_pixels, right_pixels]).all()
    ):
        raise ValueError("Invalid corresponding endpoints")
    if np.any(np.abs(left_pixels[:, 1] - right_pixels[:, 1]) > 5) or np.any(
        left_pixels[:, 0] - right_pixels[:, 0] <= 0.5
    ):
        raise ValueError("Endpoints need vertical agreement ≤5 px and positive disparity >0.5 px")
    homogeneous = cv.triangulatePoints(*projections, left_pixels.T, right_pixels.T)
    if np.any(np.abs(homogeneous[3]) < 1e-9):
        raise ValueError("Near-infinite reconstruction")
    points = (homogeneous[:3] / homogeneous[3]).T
    for projection in projections:
        projected = (projection @ np.c_[points, np.ones(len(points))].T).T
        if np.any(projected[:, 2] <= 0):
            raise ValueError("Reconstructed point behind a camera")
    if not np.isfinite(points).all():
        raise ValueError("Nonfinite reconstruction")
    return points


def endpoint_length(projections, left, right):
    _, np = vision()
    if len(left) != 2 or len(right) != 2:
        raise ValueError("Select A and B in each image")
    points = triangulate(projections, left, right)
    return float(np.linalg.norm(points[1] - points[0]))


def roi_size(projections, disparity, roi):
    """Projected rectangle at robust median depth, not segmented object dimensions."""
    _, np = vision()
    h, w = disparity.shape
    x, y, rw, rh = [int(v) for v in roi]
    if min(rw, rh) < 12 or x < 0 or y < 0 or x + rw > w or y + rh > h:
        raise ValueError("Draw an ROI at least 12 × 12 pixels entirely inside the left image")
    region = disparity[y : y + rh, x : x + rw]
    values = region[np.isfinite(region)]
    if len(values) < max(50, region.size * 0.3):
        raise ValueError(
            f"Insufficient consistent disparity inside ROI: {len(values)}/{region.size} "
            f"pixels ({100 * len(values) / region.size:.1f}%) valid; need at least "
            "30% and 50 pixels. Check calibration and stereo overlap, then use a "
            "textured object and redraw inside its surface."
        )
    d = float(np.median(values))
    spread = float((np.percentile(values, 90) - np.percentile(values, 10)) / d)
    if spread > 0.2:
        raise ValueError("ROI mixes depths (>20% disparity spread); projected size withheld")
    left = np.float64([[x, y], [x + rw, y], [x + rw, y + rh]])
    right = left - [d, 0]
    if np.any(right[:, 0] < 0):
        raise ValueError("ROI extends outside stereo overlap")
    points = triangulate(projections, left, right)
    return {
        "width_mm": float(np.linalg.norm(points[1] - points[0])),
        "height_mm": float(np.linalg.norm(points[2] - points[1])),
        "depth_mm": float(np.median(points[:, 2])),
        "valid_fraction": len(values) / region.size,
        "label": "Experimental projected rectangle at median depth; not object segmentation",
    }


def track_roi(previous, current, roi):
    """Forward/backward LK with robust affine motion; stop on insufficient support."""
    cv, np = vision()
    old, new = [cv.cvtColor(im, cv.COLOR_BGR2GRAY) for im in (previous, current)]
    mask = np.zeros_like(old)
    x, y, w, h = [int(v) for v in roi]
    mask[y : y + h, x : x + w] = 255
    points = cv.goodFeaturesToTrack(old, 100, 0.02, 5, mask=mask)
    if points is None or len(points) < 8:
        raise ValueError("Tracking lost: insufficient texture; draw ROI again")
    forward, status, _ = cv.calcOpticalFlowPyrLK(old, new, points, None)
    if forward is None:
        raise ValueError("Tracking lost")
    backward, backstatus, _ = cv.calcOpticalFlowPyrLK(new, old, forward, None)
    if backward is None:
        raise ValueError("Tracking lost")
    valid = (status.ravel() == 1) & (backstatus.ravel() == 1)
    valid &= np.linalg.norm(points - backward, axis=2).ravel() < 1
    if valid.sum() < 8:
        raise ValueError("Tracking lost: forward/backward inconsistency")
    matrix, inliers = cv.estimateAffinePartial2D(
        points[valid], forward[valid], method=cv.RANSAC, ransacReprojThreshold=2
    )
    if matrix is None or inliers.sum() < 8 or inliers.mean() < 0.6:
        raise ValueError("Tracking lost: ambiguous motion")
    scale = math.hypot(matrix[0, 0], matrix[1, 0])
    if not 0.8 < scale < 1.25:
        raise ValueError("Tracking lost: excessive scale change")
    corners = np.float32([[[x, y], [x + w, y], [x + w, y + h], [x, y + h]]])
    moved = cv.transform(corners, matrix)[0]
    low, high = np.floor(moved.min(axis=0)), np.ceil(moved.max(axis=0))
    if np.any(low < 0) or high[0] >= new.shape[1] or high[1] >= new.shape[0]:
        raise ValueError("Tracking lost: ROI left the image")
    return [int(low[0]), int(low[1]), int(high[0] - low[0]), int(high[1] - low[1])]
