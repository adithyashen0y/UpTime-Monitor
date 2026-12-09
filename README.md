<div align="center">

# Uptime Monitor

**A self-hosted website uptime monitor with a terminal-style dashboard.**
It checks your sites every 10 seconds, records status code, response time and uptime %, and logs an alert when a site goes down or recovers.

![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-gunicorn-000000?logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![Jenkins](https://img.shields.io/badge/Jenkins-CI-D24939?logo=jenkins&logoColor=white)
![AWS](https://img.shields.io/badge/AWS-EC2%20%7C%20S3%20%7C%20IAM%20%7C%20SSM-FF9900?logo=amazonwebservices&logoColor=white)
![License](https://img.shields.io/badge/License-Apache%202.0-blue)

<img src="docs/screenshots/dashboard.png" alt="Uptime Monitor dashboard" width="900">

</div>

## Features

- **Dashboard**: status, HTTP status code, response time, uptime % and last check time (IST) for each site
- **Scheduled checks**: every site is checked every 10 seconds, and the dashboard refreshes every 20 seconds
- **Status rules**: sites behind bot protection (401/403/429) count as reachable, so they are not reported as DOWN
- **Alerts**: the checker logs an alert when a site changes from UP to DOWN or back
- **Containerized**: the web app and the checker run as separate containers with Docker Compose
- **CI**: a Jenkins pipeline checks syntax, runs static analysis and builds the images on every commit
- **AWS deployment**: EC2 setup through user data, with S3 database backups through an IAM role and Systems Manager

## Architecture

```mermaid
flowchart LR
    U["Browser"] -->|"HTTP :5000"| W["web<br/>Flask + gunicorn"]
    W <-->|"read / write"| DB[("SQLite<br/>uptime-data volume")]
    C["checker<br/>Python worker"] -->|"write results"| DB
    C -->|"HTTP GET every 10s"| S["Monitored websites"]
```

| Component | Description |
| --- | --- |
| `web/` | Flask dashboard served by gunicorn: add and delete sites, view the latest status and uptime % |
| `checker/` | Background worker: checks every site on an interval and stores each result |
| `docker-compose.yml` | Runs both services, which share one SQLite database through the `uptime-data` named volume |
| `jenkins/`, `Jenkinsfile` | Custom Jenkins image and the CI pipeline definition |
| `deploy/` | EC2 user data script, S3 backup script and IAM policy |

## Quick start

Requirements: Docker with the Compose plugin.

```bash
git clone https://github.com/adithyashen0y/UpTime-Monitor.git
cd UpTime-Monitor
docker compose up -d --build
```

Open <http://localhost:5000> and add a site.

Stop it with `docker compose down`. The data is kept in the `uptime-data` volume.

## Configuration and status rules

| Setting | Value |
| --- | --- |
| Check interval | 10 seconds (`CHECK_INTERVAL` in `docker-compose.yml`, default 60 if not set) |
| Dashboard refresh | 20 seconds |
| Request timeout | 10 seconds |
| Timestamps | stored in UTC, displayed in IST |
| **UP** | HTTP status below 400, or 401 / 403 / 429 (the server responded but required auth, blocked or rate-limited the request) |
| **DOWN** | any other 4xx or 5xx status, a timeout, or a connection error |

## CI with Jenkins

```mermaid
flowchart LR
    P["git push"] --> G["GitHub"]
    G -->|"pollSCM every 5 min"| J["Jenkins"]
    J --> S1["Python syntax"] --> S2["Static analysis"] --> S3["Docker build"]
```

| Stage | What it runs |
| --- | --- |
| Python syntax | `py_compile` on all application code |
| Static analysis | `pyflakes` (unused imports, undefined names) |
| Docker build | validates `docker-compose.yml` and builds the images |

<details>
<summary><b>Jenkins setup</b></summary>

### 1. Build the Jenkins image

The official Jenkins image doesn't include Python or the Docker CLI, so `jenkins/Dockerfile` adds them:

```bash
docker build -t my-jenkins ./jenkins
```

### 2. Run Jenkins

```bash
docker run -d \
  --name jenkins \
  -p 8080:8080 \
  -v jenkins_home:/var/jenkins_home \
  -v /var/run/docker.sock:/var/run/docker.sock \
  --group-add $(stat -c %g /var/run/docker.sock) \
  -e TZ=Asia/Kolkata \
  -e JAVA_OPTS="-Duser.timezone=Asia/Kolkata" \
  my-jenkins
```

- `jenkins_home` volume: keeps jobs, builds and users when the container is recreated
- `docker.sock`: lets Jenkins use the host's Docker engine to build images (Docker-out-of-Docker)
- `--group-add`: gives Jenkins permission to use that socket. `stat -c %g /var/run/docker.sock` prints the host's docker group ID.
- `TZ` and `JAVA_OPTS`: show build times in IST instead of UTC

### 3. Create the job

1. Get the initial admin password: `docker exec jenkins cat /var/jenkins_home/secrets/initialAdminPassword`
2. Open <http://localhost:8080>, install the suggested plugins and create an admin user
3. **New Item** → **Pipeline** → Definition: **Pipeline script from SCM** → Git → this repository's URL → branch `*/main` → Script Path `Jenkinsfile`

> Mounting `docker.sock` gives the container full control of the host's Docker engine. Use it only on a machine you control.

</details>

## Deployment on AWS

```mermaid
flowchart LR
    SSM["Systems Manager<br/>State Manager schedule"] -->|"runs backup.sh"| EC2["EC2<br/>Docker Compose"]
    EC2 -->|"IAM role credentials"| S3[("S3 bucket<br/>DB backups")]
```

The application runs on a single EC2 instance. The instance uses an **IAM role** with a least-privilege policy, so no access keys are stored on the server. Database backups are uploaded to S3 on a schedule and can be restored with a few commands.

<details>
<summary><b>Deployment steps</b></summary>

### 1. S3 bucket and IAM role

- Create a private S3 bucket (Block all public access on, Versioning on).
- Create an IAM policy from `deploy/iam-policy.json`, replacing `your-bucket-name` with your bucket.
  - It allows `s3:ListBucket`, `s3:PutObject` and `s3:GetObject` on that bucket only. There is no delete permission, so a compromised server can't remove backups.
- Create an IAM role for **EC2** with that policy and `AmazonSSMManagedInstanceCore`.

### 2. EC2 instance

- AMI: Ubuntu 24.04. Instance type: `t2.micro` or `t3.micro`.
- Security group: SSH (22) from your IP only, and TCP 5000 from anywhere.
- Advanced details:
  - **IAM instance profile:** the role from step 1.
  - **User data:** `deploy/user-data.sh`. It runs once on first boot: it installs Docker and the AWS CLI, clones this repository and starts the app.
- After 3–5 minutes, open `http://<public-ip>:5000`.
- If the setup failed, check `/var/log/cloud-init-output.log` on the instance.

### 3. Backups to S3

- Copy `deploy/backup.sh` to `/home/ubuntu/backup.sh` on the instance, set `BUCKET`, and run `chmod +x`.
- Test it once: `~/backup.sh`
- Schedule it with **Systems Manager → State Manager**:
  - Document: `AWS-RunShellScript`
  - Command: `sudo -u ubuntu /home/ubuntu/backup.sh`
  - Schedule: `cron(0 2 * * ? *)` (daily at 02:00 UTC)

The script uses SQLite's backup API, so it takes a consistent copy while the checker is still writing.

### 4. Restore from S3

```bash
cd ~/UpTime-Monitor
aws s3 cp s3://<bucket>/backups/<file>.db ./restore.db
docker compose stop
docker compose cp ./restore.db web:/data/uptime.db
docker compose start
```

`docker compose stop` keeps the data volume. Don't use `down -v`, because it deletes the volume.

</details>

## Project structure

```text
UpTime-Monitor/
├── web/                     # Flask dashboard (gunicorn)
│   ├── app.py
│   ├── templates/index.html
│   └── Dockerfile
├── checker/                 # Background worker that checks the sites
│   ├── checker.py
│   └── Dockerfile
├── jenkins/Dockerfile       # Jenkins image with Python and the Docker CLI
├── Jenkinsfile              # CI pipeline
├── deploy/                  # EC2 user data, S3 backup script, IAM policy
├── docs/screenshots/        # Images used in this README
└── docker-compose.yml
```

## Roadmap

- [x] Flask dashboard and checker worker
- [x] Docker and Docker Compose
- [x] Jenkins CI pipeline
- [x] AWS EC2 deployment with an IAM role and S3 backups
- [ ] PostgreSQL instead of SQLite
- [ ] CI pushes images to a container registry
- [ ] Kubernetes manifests
- [ ] Terraform for the AWS infrastructure
- [ ] Prometheus and Grafana monitoring

## License

Licensed under the [Apache License 2.0](LICENSE).
