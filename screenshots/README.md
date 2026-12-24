aree# Screenshots Checklist

Save your screenshots here with these exact filenames so they render automatically in `../README.md`:

- `01-cluster-status.png` — output of `kubectl get pv,pvc,statefulsets,deployments,pods,svc,hpa`
- `02-api-and-auth.png` — `curl` tests (`GET /`, `POST /data`, `GET /data`) and MongoDB auth rejection vs success
- `03-persistence-test.png` — deleting `pod/mongodb-0` and verifying data still exists after restart
- `04-hpa-autoscaling.png` — `kubectl get hpa flask-hpa` showing CPU `>70%` and replicas scaled from `2` to `3+`
