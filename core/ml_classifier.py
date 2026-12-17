"""Local scikit-learn TF-IDF + LogisticRegression classifier for academic doubt subjects."""

from pathlib import Path
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

MODEL_PATH = Path(__file__).resolve().parent / "ml_artifacts" / "doubt_classifier.joblib"

TRAINING_SAMPLES: list[tuple[str, str]] = [
    # Operating Systems
    ("What is deadlock and Coffman four necessary conditions?", "Operating Systems"),
    ("Explain Bankers algorithm for deadlock avoidance with safe sequence", "Operating Systems"),
    ("Difference between process and thread in operating system", "Operating Systems"),
    ("Explain paging, segmentation, and virtual memory page replacement LRU", "Operating Systems"),
    ("What is CPU scheduling FCFS SJF Round Robin turnaround time", "Operating Systems"),
    ("Explain semaphore, mutex, and producer consumer synchronization problem", "Operating Systems"),
    ("What is thrashing and Belady anomaly in FIFO page replacement", "Operating Systems"),
    ("Difference between preemptive and non-preemptive kernel scheduling", "Operating Systems"),
    ("Explain context switching and Process Control Block PCB", "Operating Systems"),
    ("What is dining philosophers problem and starvation", "Operating Systems"),
    ("Explain demand paging and page fault handling steps", "Operating Systems"),
    ("What is inode and file allocation table in OS", "Operating Systems"),
    ("Explain fork system call and zombie orphan process", "Operating Systems"),
    ("What is critical section problem and Peterson solution", "Operating Systems"),
    # DBMS
    ("Explain normalization 1NF 2NF 3NF and BCNF in DBMS", "DBMS"),
    ("What are ACID properties in database transactions", "DBMS"),
    ("Difference between primary key, candidate key, and foreign key", "DBMS"),
    ("Explain B-tree and B+ tree indexing in database management", "DBMS"),
    ("What is two-phase locking 2PL and conflict serializability", "DBMS"),
    ("Write SQL query using INNER JOIN, GROUP BY, and HAVING", "DBMS"),
    ("Explain ER diagram entities, attributes, and cardinality", "DBMS"),
    ("What is dirty read, lost update, and phantom read in concurrency", "DBMS"),
    ("Difference between DDL, DML, DCL, and TCL SQL commands", "DBMS"),
    ("Explain functional dependency and lossless join decomposition", "DBMS"),
    ("What is write-ahead logging and checkpoint recovery in DBMS", "DBMS"),
    ("Difference between clustered and non-clustered index", "DBMS"),
    ("Explain relational algebra selection projection and natural join", "DBMS"),
    ("What is view and materialized view in SQL", "DBMS"),
    # Data Structures & Algorithms
    ("Explain binary search time complexity O(log n) and implementation", "Data Structures & Algorithms"),
    ("How does quicksort and mergesort divide and conquer work", "Data Structures & Algorithms"),
    ("Explain BFS and DFS graph traversal using queue and stack", "Data Structures & Algorithms"),
    ("What is Dijkstra shortest path algorithm with priority queue", "Data Structures & Algorithms"),
    ("Explain dynamic programming 0/1 knapsack and memoization", "Data Structures & Algorithms"),
    ("How to detect cycle in a linked list using Floyd tortoise hare", "Data Structures & Algorithms"),
    ("Explain AVL tree rotations LL RR LR RL balancing", "Data Structures & Algorithms"),
    ("What is min heap, max heap, and heap sort complexity", "Data Structures & Algorithms"),
    ("Explain Kruskal and Prim minimum spanning tree algorithm", "Data Structures & Algorithms"),
    ("How does hash table handle collision using chaining and probing", "Data Structures & Algorithms"),
    ("Explain trie data structure for prefix string matching", "Data Structures & Algorithms"),
    ("What is topological sorting in Directed Acyclic Graph DAG", "Data Structures & Algorithms"),
    ("Explain Big O, Omega, and Theta asymptotic notation", "Data Structures & Algorithms"),
    ("Reverse a binary tree or find lowest common ancestor", "Data Structures & Algorithms"),
    # Computer Networks
    ("Explain OSI 7 layers and TCP/IP protocol stack", "Computer Networks"),
    ("Difference between TCP three-way handshake and UDP", "Computer Networks"),
    ("What is IPv4 subnetting, CIDR mask, and default gateway", "Computer Networks"),
    ("Explain DNS resolution, ARP, and DHCP in computer networks", "Computer Networks"),
    ("What is CSMA/CD, CSMA/CA, and sliding window protocol", "Computer Networks"),
    ("Explain distance vector routing RIP and link state OSPF", "Computer Networks"),
    ("Difference between HTTP, HTTPS, TLS handshake, and SSL", "Computer Networks"),
    ("What is congestion control slow start and AIMD in TCP", "Computer Networks"),
    ("Explain CRC cyclic redundancy check and Hamming code error detection", "Computer Networks"),
    ("Difference between hub, switch, and router in networking", "Computer Networks"),
    ("What is NAT network address translation and port forwarding", "Computer Networks"),
    ("Explain BGP border gateway protocol and autonomous systems", "Computer Networks"),
    ("What is packet switching vs circuit switching delay", "Computer Networks"),
    ("Explain socket programming client server communication", "Computer Networks"),
    # Mathematics
    ("Solve quadratic equation and find complex roots using discriminant", "Mathematics"),
    ("Find eigenvalues and eigenvectors of a 3x3 matrix using determinant", "Mathematics"),
    ("Evaluate definite integral using integration by parts and substitution", "Mathematics"),
    ("State and prove Bayes theorem in conditional probability", "Mathematics"),
    ("Find limit, continuity, and differentiability using L'Hopital rule", "Mathematics"),
    ("Expand binomial theorem general term and middle term", "Mathematics"),
    ("Find sum of arithmetic progression AP and geometric progression GP", "Mathematics"),
    ("Solve differential equation using integrating factor linear ODE", "Mathematics"),
    ("Find equation of tangent and normal to parabola and ellipse", "Mathematics"),
    ("Calculate dot product, cross product, and scalar triple product of vectors", "Mathematics"),
    ("Find shortest distance between two skew lines in 3D geometry", "Mathematics"),
    ("Solve permutation and combination circular arrangement problems", "Mathematics"),
    ("Prove trigonometric identities sin cos tan inverse functions", "Mathematics"),
    ("Find variance and standard deviation of grouped data", "Mathematics"),
    # Physics
    ("State Newton laws of motion, friction, and free body diagram", "Physics"),
    ("Derive moment of inertia of solid sphere and cylinder rotational motion", "Physics"),
    ("Explain Gauss law in electrostatics and electric flux", "Physics"),
    ("State Kirchhoff voltage law KVL and current law KCL circuits", "Physics"),
    ("Explain Faraday law of electromagnetic induction and Lenz law", "Physics"),
    ("Derive mirror formula, lens maker formula, and Young double slit interference", "Physics"),
    ("Explain first and second law of thermodynamics Carnot engine efficiency", "Physics"),
    ("State Bernoulli theorem and continuity equation in fluid mechanics", "Physics"),
    ("Explain photoelectric effect Einstein equation and de Broglie wavelength", "Physics"),
    ("Derive escape velocity and orbital velocity in gravitation", "Physics"),
    ("Explain simple harmonic motion SHM time period of pendulum", "Physics"),
    ("What is p-n junction diode, Zener diode, and logic gates", "Physics"),
    ("Explain Biot-Savart law and Ampere circuital law magnetism", "Physics"),
    ("Calculate Doppler effect frequency shift in sound waves", "Physics"),
    # Chemistry
    ("Explain hybridization sp sp2 sp3 and VSEPR molecular geometry", "Chemistry"),
    ("State Le Chatelier principle in chemical equilibrium", "Chemistry"),
    ("Write Nernst equation and calculate EMF of electrochemical cell", "Chemistry"),
    ("Compare SN1 and SN2 nucleophilic substitution reaction mechanisms", "Chemistry"),
    ("Explain Markovnikov rule, ozonolysis, and aldol condensation", "Chemistry"),
    ("Determine order of reaction and half life in chemical kinetics", "Chemistry"),
    ("Explain crystal field theory CFT and IUPAC naming of coordination compounds", "Chemistry"),
    ("State Raoult law, elevation in boiling point, and osmotic pressure", "Chemistry"),
    ("Explain inductive effect, resonance, and hyperconjugation in GOC", "Chemistry"),
    ("Compare atomic radius, ionization enthalpy, and electronegativity trends", "Chemistry"),
    ("Explain Cannizzaro reaction and Hofmann bromamide degradation", "Chemistry"),
    ("Calculate pH of buffer solution using Henderson-Hasselbalch equation", "Chemistry"),
    ("Explain Heisenberg uncertainty principle and quantum numbers", "Chemistry"),
    ("Describe extraction of iron and roasting calcination in metallurgy", "Chemistry"),
]

_CACHED_MODEL = None


def build_pipeline() -> Pipeline:
    return Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, lowercase=True)),
        ("clf", LogisticRegression(max_iter=1000)),
    ])


def train_doubt_classifier(save_path: Path | None = None) -> dict:
    """Evaluate on 80/20 split, fit on full dataset, and persist joblib artifact."""
    target_path = save_path or MODEL_PATH
    texts = [t for t, _ in TRAINING_SAMPLES]
    labels = [y for _, y in TRAINING_SAMPLES]

    x_train, x_test, y_train, y_test = train_test_split(
        texts, labels, test_size=0.2, random_state=42, stratify=labels
    )
    eval_pipe = build_pipeline()
    eval_pipe.fit(x_train, y_train)
    acc = float(accuracy_score(y_test, eval_pipe.predict(x_test)))

    full_pipe = build_pipeline()
    full_pipe.fit(texts, labels)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(full_pipe, target_path)

    global _CACHED_MODEL
    _CACHED_MODEL = full_pipe
    return {
        "accuracy": round(acc, 4),
        "samples": len(texts),
        "classes": sorted(set(labels)),
        "model_path": str(target_path),
    }


def _get_model():
    global _CACHED_MODEL
    if _CACHED_MODEL is not None:
        return _CACHED_MODEL
    if MODEL_PATH.exists():
        _CACHED_MODEL = joblib.load(MODEL_PATH)
        return _CACHED_MODEL
    train_doubt_classifier(MODEL_PATH)
    return _CACHED_MODEL


def predict_doubt_subject(text: str, min_confidence: float = 0.20) -> tuple[str, float]:
    """Predict academic subject locally using the trained scikit-learn classifier."""
    clean = (text or "").strip()
    if not clean:
        return "General", 0.0
    model = _get_model()
    probs = model.predict_proba([clean])[0]
    best_idx = int(probs.argmax())
    conf = float(probs[best_idx])
    label = str(model.classes_[best_idx])
    if conf < min_confidence:
        return "General", round(conf, 4)
    return label, round(conf, 4)
