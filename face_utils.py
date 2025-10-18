import face_recognition, cv2, numpy as np, pickle, os, base64

ENC_DIR = 'encodings'
os.makedirs(ENC_DIR, exist_ok=True)

def b64_to_image(b64str):
    """
    Convert a base64 string to a cv2 image (numpy array).
    Handles data URLs and raw base64.
    Returns None if decoding fails.
    """
    try:
        header, data = b64str.split(',',1) if ',' in b64str else ('', b64str)
        img_bytes = base64.b64decode(data)
        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        return img
    except Exception:
        return None

def save_encoding_from_b64(college_id, b64str):
    """
    Save the face encoding for a given college_id from a base64 image string.
    Returns True if a face is found and saved, False otherwise.
    """
    img = b64_to_image(b64str)
    if img is None:
        return False
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    locs = face_recognition.face_locations(rgb)
    if not locs:
        return False
    encs = face_recognition.face_encodings(rgb, locs)
    if encs:
        # Save the first face encoding found
        path = os.path.join(ENC_DIR, f'{college_id}.pkl')
        with open(path, 'wb') as f:
            pickle.dump(encs[0], f)
        return True
    return False

def recognize_from_b64(b64str, threshold=0.55):
    """
    Recognize a face from a base64 image string.
    Returns the college_id if a match is found, else None.
    Supports multiple faces in the input, returns the first match.
    Threshold of 0.55 allows for facial expression variations while maintaining security.
    """
    try:
        import face_recognition_models
        print("face_recognition_models path:", face_recognition_models.__file__)
    except ImportError as e:
        print("Import error details:", str(e))
    img = b64_to_image(b64str)
    if img is None:
        return None
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    locs = face_recognition.face_locations(rgb)
    if not locs:
        return None
    encs = face_recognition.face_encodings(rgb, locs)
    if not encs:
        return None
    # Load all known encodings into memory for faster search
    known_encodings = {}
    for fn in os.listdir(ENC_DIR):
        if not fn.endswith('.pkl'):
            continue
        path = os.path.join(ENC_DIR, fn)
        try:
            with open(path, 'rb') as f:
                known_encodings[os.path.splitext(fn)[0]] = pickle.load(f)
        except Exception:
            continue
    for enc in encs:
        for college_id, known in known_encodings.items():
            try:
                matches = face_recognition.compare_faces([known], enc, tolerance=threshold)
                if True in matches:
                    return college_id
            except Exception:
                continue
    return None

def is_face_registered(b64str, threshold=0.55):
    """
    Check if a face from a base64 image string matches any existing student.
    Returns True if face exists, False otherwise.
    Using a threshold of 0.55 to better handle facial expressions.
    """
    img = b64_to_image(b64str)
    if img is None:
        return False
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    locs = face_recognition.face_locations(rgb)
    if not locs:
        return False
    encs = face_recognition.face_encodings(rgb, locs)
    if not encs:
        return False
    
    # Load and check against all existing encodings
    for fn in os.listdir(ENC_DIR):
        if not fn.endswith('.pkl'):
            continue
        path = os.path.join(ENC_DIR, fn)
        try:
            with open(path, 'rb') as f:
                known = pickle.load(f)
                matches = face_recognition.compare_faces([known], encs[0], tolerance=threshold)
                if True in matches:
                    return True
        except Exception:
            continue
    return False

def remove_encoding(college_id):
    """
    Remove the saved encoding for a given college_id.
    Returns True if removed, False if not found.
    """
    path = os.path.join(ENC_DIR, f'{college_id}.pkl')
    if os.path.exists(path):
        os.remove(path)
        return True
    return False
