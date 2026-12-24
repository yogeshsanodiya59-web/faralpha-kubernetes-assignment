# Flask + MongoDB on Kubernetes (Minikube)

A containerized Python Flask application connected to an authenticated MongoDB StatefulSet, deployed on Kubernetes with persistent storage, internal DNS resolution, resource requests/limits, and Horizontal Pod Autoscaling (HPA).

## Project Structure

```text
flask-mongodb-app/
├── app.py                        # Flask app supporting authenticated MongoDB URIs
├── requirements.txt              # Python dependencies
├── Dockerfile                    # Container build recipe for the Flask app
├── .dockerignore                 # Excludes local files (venv, .env, k8s/, screenshots/) from image
├── .gitignore                    # Excludes venv/, .env, and __pycache__/ from Git
├── .env                          # Local Part 1 environment variable
├── README.md                     # Deployment guide, explanations & testing scenarios
├── screenshots/                  # Verification screenshots (cluster, auth, persistence, HPA)
└── k8s/
    ├── mongodb-secret.yaml       # Secret for MongoDB root username & password
    ├── mongodb-pv-pvc.yaml       # PersistentVolume & PersistentVolumeClaim (1Gi)
    ├── mongodb-service.yaml      # Headless ClusterIP Service (internal-only access)
    ├── mongodb-statefulset.yaml  # MongoDB StatefulSet with auth & persistent volume
    ├── flask-deployment.yaml     # Flask Deployment (2 replicas, probes, limits)
    ├── flask-service.yaml        # NodePort Service (external access on port 30007)
    └── flask-hpa.yaml            # HPA (2-5 replicas, target 70% CPU utilization)
```

---

## 1. Prerequisites

- **Docker** (Docker Desktop running)
- **kubectl** (`v1.34.1` or compatible)
- **Minikube** (install on Windows via `winget install Kubernetes.minikube` or download from https://minikube.sigs.k8s.io/docs/start/)
- *(Optional)* A **Docker Hub** account to push the Flask image to a container registry

---

## 2. Build & Push the Docker Image

From inside `flask-mongodb-app/`:

```bash
# Build the image locally
docker build -t <your-dockerhub-username>/flask-mongodb-app:latest .

# Log in to Docker Hub
docker login

# Push the image to Docker Hub
docker push <your-dockerhub-username>/flask-mongodb-app:latest
```

Then update `image:` in `k8s/flask-deployment.yaml` to `<your-dockerhub-username>/flask-mongodb-app:latest`.

### Option B: Load Local Image Directly into Minikube (No Registry Needed)

If you want to test locally without pushing to Docker Hub:

```bash
docker build -t flask-mongodb-app:latest .
minikube image load flask-mongodb-app:latest
```

---

## 3. Deploy on Minikube

### Step 1: Start Minikube & Enable Metrics Server
The `metrics-server` addon is **required** so the Horizontal Pod Autoscaler (HPA) can read pod CPU utilization.

```bash
minikube start --driver=docker
minikube addons enable metrics-server
```

### Step 2: Apply Kubernetes Manifests
Apply the manifests in order (or apply the whole `k8s/` folder):

```bash
# 1. Secret & Storage
kubectl apply -f k8s/mongodb-secret.yaml
kubectl apply -f k8s/mongodb-pv-pvc.yaml

# 2. MongoDB Service & StatefulSet
kubectl apply -f k8s/mongodb-service.yaml
kubectl apply -f k8s/mongodb-statefulset.yaml

# 3. Wait for MongoDB to become Ready
kubectl wait --for=condition=ready pod/mongodb-0 --timeout=120s

# 4. Flask Deployment, Service & HPA
kubectl apply -f k8s/flask-deployment.yaml
kubectl apply -f k8s/flask-service.yaml
kubectl apply -f k8s/flask-hpa.yaml
```

### Step 3: Verify All Resources

```bash
kubectl get pv,pvc
kubectl get secrets
kubectl get statefulsets,deployments,pods
kubectl get services
kubectl get hpa
```

### Step 4: Access the Flask Application
```bash
# Automatically opens or prints the Minikube URL for flask-service
minikube service flask-service --url
```
*(Alternatively, forward the port locally with `kubectl port-forward service/flask-service 5000:5000` and open `http://localhost:5000`.)*

---

## 4. How MongoDB Authentication Works

1. `k8s/mongodb-secret.yaml` stores `MONGO_INITDB_ROOT_USERNAME` and `MONGO_INITDB_ROOT_PASSWORD` in a Kubernetes `Secret` (`mongodb-secret`).
2. `k8s/mongodb-statefulset.yaml` injects those two env vars into the official `mongo:latest` container. On first initialization against an empty `/data/db` directory, MongoDB automatically creates that root user in the `admin` database and enforces authentication.
3. `k8s/flask-deployment.yaml` injects the same Secret credentials along with `MONGO_HOST=mongodb-service`, `MONGO_PORT=27017`, `MONGO_DB=flask_db`, and `MONGO_AUTH_SOURCE=admin`.
4. `app.py` builds the authenticated connection string using `urllib.parse.quote_plus()` (safe for special characters in passwords):
   ```text
   mongodb://<username>:<password>@mongodb-service:27017/?authSource=admin
   ```
   *(If `MONGODB_URI` is explicitly set, it takes priority; if no credentials are set, it falls back to unauthenticated `localhost:27017` for Part 1 compatibility.)*

---

## 5. DNS Resolution in Kubernetes

Kubernetes runs an internal DNS server (**CoreDNS**) inside the `kube-system` namespace. Every Service created in the cluster automatically receives a DNS record in this format:

```text
<service-name>.<namespace>.svc.cluster.local
```

For our MongoDB headless Service (`mongodb-service` in the `default` namespace):
- **Service FQDN**: `mongodb-service.default.svc.cluster.local`
- **Short name (same namespace)**: `mongodb-service`
- **Per-pod StatefulSet FQDN**: `mongodb-0.mongodb-service.default.svc.cluster.local`

### How Flask Connects to MongoDB
1. Flask runs `MongoClient("mongodb://...@mongodb-service:27017/?authSource=admin")`.
2. Inside the Flask pod, `/etc/resolv.conf` points to CoreDNS with search domains like `default.svc.cluster.local svc.cluster.local cluster.local`.
3. CoreDNS resolves `mongodb-service` directly to the pod IP of `mongodb-0` (because `clusterIP: None` makes it a headless Service).
4. Traffic flows over the cluster's internal pod network to `mongodb-0:27017`. MongoDB is **never** exposed outside the cluster.

---

## 6. Resource Requests and Limits

| Resource | Request | Limit |
| :--- | :--- | :--- |
| **CPU** | `200m` (`0.2` CPU) | `500m` (`0.5` CPU) |
| **Memory** | `250Mi` | `500Mi` |

These values are configured for **both** the Flask and MongoDB containers.

- **Requests** tell the Kubernetes scheduler the *minimum* guaranteed CPU and memory a pod needs. The scheduler only places the pod on a node that has at least that much free capacity. **HPA also uses CPU requests as the denominator** when computing `%` utilization (e.g., `70%` of `200m` = `140m`).
- **Limits** set the *hard ceiling* a container cannot exceed:
  - If a container exceeds its **CPU limit**, Linux CFS throttles it (it slows down, but stays alive).
  - If a container exceeds its **memory limit**, the kernel **OOMKills** it (`OOMKilled`), and Kubernetes restarts the pod.

---

## 7. Design Choices & Alternatives Considered

| Choice Made | Why | Alternative Considered & Why Not Chosen |
| :--- | :--- | :--- |
| **StatefulSet** for MongoDB | Gives stable pod identity (`mongodb-0`), ordered lifecycle, and clean binding to persistent storage—essential for stateful databases. | **Deployment**: Designed for stateless pods with random names; less safe for databases. |
| **Headless `ClusterIP` Service** (`clusterIP: None`) for MongoDB | Restricts MongoDB strictly inside the cluster and enables direct per-pod DNS (`mongodb-0.mongodb-service`) required by StatefulSets. | **`NodePort` / `LoadBalancer`**: Would unnecessarily expose the database externally and increase attack surface. |
| **`NodePort` Service** (`30007`) for Flask | Works out-of-the-box on Minikube/local clusters, exposes Flask internally on port `5000` and externally via `minikube service` or `<node-ip>:30007`. | **`LoadBalancer`**: Requires a cloud provider or `minikube tunnel` locally. **Ingress**: Extra setup not required for a single-service app. |
| **Kubernetes `Secret`** for credentials | Keeps passwords out of `app.py`, `Dockerfile`, and Deployment YAML. | **Plaintext env vars / ConfigMap**: Exposes credentials directly in source control and manifests. |
| **`PV` + `PVC`** (`hostPath: /data/mongodb`, `Retain`) | Simple, deterministic local persistence on Minikube; data survives pod deletion/restarts. | **EmptyDir**: Lost whenever a pod restarts. **Cloud StorageClass (e.g. EBS/PD)**: Only available on managed cloud clusters. |
| **HPA `autoscaling/v2`** | Current stable API supporting percentage-based CPU targets (`70%`) with `minReplicas: 2`, `maxReplicas: 5`. | **`autoscaling/v1`**: Older legacy API with fewer metric options. |

---

## 8. Cookie Point: Testing Scenarios

### A. Functional API & Authentication Test
In **Terminal 1** (keep running):
```bash
kubectl port-forward service/flask-service 5000:5000
```

In **Terminal 2**:
```bash
# 1. Check root endpoint
curl http://localhost:5000/

# 2. Insert data via POST
curl -X POST -H "Content-Type: application/json" \
  -d '{"name":"Yogesh","role":"Intern","env":"k8s"}' http://localhost:5000/data

# 3. Retrieve data via GET
curl http://localhost:5000/data
```

Verify unauthenticated access to MongoDB is **rejected**:
```bash
kubectl exec mongodb-0 -- mongosh --quiet --eval "db.adminCommand('listDatabases')"
# Expected: MongoServerError: Command listDatabases requires authentication

kubectl exec mongodb-0 -- mongosh --quiet -u admin -p secretpassword123 \
  --authenticationDatabase admin --eval "db.getSiblingDB('flask_db').data.find().toArray()"
# Expected: returns inserted documents
```

### B. Persistence Test (Pod Deletion)
```bash
kubectl delete pod mongodb-0
kubectl wait --for=condition=ready pod/mongodb-0 --timeout=120s
curl http://localhost:5000/data
# Expected: previously inserted documents are still present!
```

### C. Autoscaling (HPA) Load Test
Open **Terminal 1** to watch HPA and pods:
```bash
kubectl get hpa flask-hpa -w
```

In **Terminal 2**, generate high CPU traffic using a temporary `busybox` pod hitting `flask-service`:
```bash
kubectl run -i --tty load-generator --rm --image=busybox:1.36 --restart=Never -- \
  /bin/sh -c "while sleep 0.01; do wget -q -O- http://flask-service:5000/; done"
```

**Expected behavior**:
- CPU utilization rises above `70%` of the `200m` request (`> 140m` per pod).
- `flask-hpa` scales `flask-deployment` from `2` up to `5` replicas.
- After stopping the load generator (`Ctrl+C`), HPA waits for the cooldown window (~5 minutes by default) and scales back down to `2` replicas.

### D. Actual Verified Test Results

All tests below were executed against the live Minikube cluster:

| Test | Observed Result | Status |
| :--- | :--- | :--- |
| **API CRUD (`GET /`, `POST /data`, `GET /data`)** | Inserted `{"name":"Yogesh","env":"k8s"}` via `flask-service` and retrieved it cleanly. | Passed |
| **Unauthenticated MongoDB access** | `mongosh --eval "db.adminCommand('listDatabases')"` failed with `MongoServerError: Command listDatabases requires authentication`. | Passed |
| **Authenticated MongoDB access** | `mongosh -u admin -p ... --authenticationDatabase admin` returned `[{ name: 'Yogesh', env: 'k8s' }]`. | Passed |
| **Persistence across pod deletion** | Deleted `pod/mongodb-0`; after StatefulSet recreated it (`1/1 Running`), `[{ name: 'Yogesh', env: 'k8s' }]` was still present from `mongodb-pv` / `mongodb-pvc`. | Passed |
| **HPA autoscaling load test** | Ran 4 parallel `wget` loops in `busybox` against `http://flask-service:5000/`. CPU climbed from `0%/70%` to **`103%/70%`**, and `flask-hpa` automatically scaled `flask-deployment` from **`2` to `3` replicas** (`flask-deployment-7ddd647dc5-s4ppn` became `1/1 Running`). | Passed |

### E. Issues Encountered & Troubleshooting
- **`C:` drive full during `minikube start`**: Set `MINIKUBE_HOME=/d/.minikube` so Minikube stores its image cache and profile on the `D:` drive.
- **`minikube service flask-service --url` hangs on Windows (Docker driver)**: Because Docker driver opens an interactive tunnel, capturing it with `URL=$(...)` waits indefinitely. Use `kubectl port-forward service/flask-service 5000:5000` in one terminal and `curl http://localhost:5000` in a second terminal.
- **`HPA shows <unknown>/70%`**: `metrics-server` needs ~30–60 seconds after enabling (`minikube addons enable metrics-server`) before CPU percentages appear.
- **`ImagePullBackOff` on Flask pods**: Make sure you loaded the local image into Minikube (`minikube image load flask-mongodb-app:latest`) or updated the image name in `k8s/flask-deployment.yaml` to your pushed Docker Hub image.
- **`Authentication failed` in Flask logs**: Check `kubectl logs -l app=flask-app` and verify `MONGO_AUTH_SOURCE=admin` and that `mongodb-secret` was applied before `mongodb-0` initialized `/data/db`.
- **Clean up**:
  ```bash
  kubectl delete -f k8s/
  ```

---

## 9. Screenshots

Add your terminal screenshots inside the `screenshots/` folder using the filenames below:

### Cluster Status (`pv, pvc, statefulsets, deployments, pods, svc, hpa`)
![Cluster Status](<img width="970" height="706" alt="image" src="https://github.com/user-attachments/assets/2d7a72d5-599f-4151-bb3a-d897c5b0781b" />
screenshots/01-cluster-status.png)

### API Endpoints & MongoDB Authentication
![API and MongoDB Auth]<img width="936" height="587" alt="image" src="https://github.com/user-attachments/assets/4095365a-bc66-4b55-9bd1-200fa9386940" />


### Data Persistence Across Pod Restart
![Persistence Test]<img width="1083" height="225" alt="image" src="https://github.com/user-attachments/assets/62ccc1aa-483e-42da-9df1-2eed0110ca05" />


### HPA Autoscaling Under Load (CPU > 70%, Replicas Scaling Up)
![HPA Autoscaling 
Originally the replicas were 2 , and during more traffic the replicas gets increased and wheen the traffic decreases the cpu efficeny also  gets stable and replicas also decreases ]<img width="938" height="258" alt="image" src="https://github.com/user-attachments/assets/ce8c3a61-9b77-4561-a993-5b5fdc0cb684" />

