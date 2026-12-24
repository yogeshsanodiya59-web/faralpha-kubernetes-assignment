aree# Screenshots Checklist

Save your screenshots here with these exact filenames so they render automatically in `../README.md`:

- `01-cluster-status.png` — output of `kubectl get pv,pvc,statefulsets,deployments,pods,svc,hpa`
<img width="970" height="706" alt="image" src="https://github.com/user-attachments/assets/0ba96ae6-daeb-4b38-82f2-d245eebeb6f7" />

- `02-api-and-auth.png` — `curl` tests (`GET /`, `POST /data`, `GET /data`) and MongoDB auth rejection vs success
<img width="936" height="587" alt="image" src="https://github.com/user-attachments/assets/d5231a87-611d-48da-8b40-b1dfef61ff7d" />

- `03-persistence-test.png` — deleting `pod/mongodb-0` and verifying data still exists after restart
<img width="1083" height="225" alt="image" src="https://github.com/user-attachments/assets/c494690d-81cc-4b25-a745-c8336a50dcb6" />


- `04-hpa-autoscaling.png` — `kubectl get hpa flask-hpa` showing CPU `>70%` and replicas scaled from `2` to `3+`
<img width="938" height="258" alt="image" src="https://github.com/user-attachments/assets/a04b5e24-a62f-4ae1-80b6-79a5f960d1bd" />
