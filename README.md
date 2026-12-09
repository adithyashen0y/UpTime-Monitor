# Uptime-Monitor

Checks your websites every **10 seconds** and shows whether each one is UP or DOWN, with response time and uptime %.
Logs an alert when a site goes down or comes back up.

**Built with:** Python (Flask), SQLite, Docker, Docker Compose, Jenkins, AWS (EC2, S3, IAM, Systems Manager)

**Planned:** PostgreSQL, Nginx, Kubernetes

## How it works

| Part | What it does |
| --- | --- |
| `web/` | Flask dashboard: add and delete sites, see the latest status and uptime % |
| `checker/` | Background worker: checks every site every 10 seconds and saves the result |
| `docker-compose.yml` | Runs both containers, which share one database through the `uptime-data` volume |
| `jenkins/` | Custom Jenkins image used for CI |
| `Jenkinsfile` | The CI pipeline |
| `deploy/` | AWS setup script, S3 backup script and IAM policy |

## Timings and rules

- **Site checks:** every **10 seconds**. Change `CHECK_INTERVAL` in `docker-compose.yml` (default 60 if not set).
- **Dashboard refresh:** every **20 seconds**.
- **Timeout:** a site that doesn't answer within **10 seconds** is DOWN.
- **Times:** stored in UTC and shown in **IST**.
- **UP:** status code below 400, or 401/403/429 (the site answered but blocked or rate-limited the checker, e.g. Cloudflare bot protection).
- **DOWN:** any other error code (like 404 or 500), a timeout, or no connection.

## Run the app

```bash
docker compose up -d --build
```

Open <http://localhost:5000> and add a site.

Stop it with `docker compose down`. Your data is kept in the `uptime-data` volume.

## CI with Jenkins

Every new commit is checked automatically. Jenkins polls GitHub every 5 minutes and runs:

1. **Python syntax**: `py_compile` on all app code
2. **Static analysis**: `pyflakes` (unused imports, undefined names)
3. **Docker build**: validates `docker-compose.yml` and builds the images

### 1. Build the Jenkins image

The official Jenkins image doesn't include Python or Docker, so `jenkins/Dockerfile` adds them:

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
- `TZ` and `JAVA_OPTS`: show build times in IST (Indian time) instead of UTC

### 3. Set up the job

1. Get the first-time password: `docker exec jenkins cat /var/jenkins_home/secrets/initialAdminPassword`
2. Open <http://localhost:8080>, install the suggested plugins and create an admin user
3. **New Item** → **Pipeline** → Definition: **Pipeline script from SCM** → Git → this repo's URL → branch `*/main` → Script Path `Jenkinsfile`

> Sharing `docker.sock` gives the container full control of the host's Docker. That's fine on a personal machine, but don't do it on shared servers.

## Deploy to AWS

Runs on one EC2 instance, with daily database backups to S3.

### 1. S3 bucket and IAM role

- Create a private S3 bucket (Block all public access on, Versioning on).
- Create an IAM policy from `deploy/iam-policy.json`. Replace `your-bucket-name` with your bucket.
  - It allows list, upload and download on that one bucket only. There's no delete, so a hacked server can't wipe the backups.
- Create an IAM role for **EC2** with that policy and `AmazonSSMManagedInstanceCore`.
  - The instance gets temporary credentials from the role, so no access keys are stored on the server.

### 2. EC2 instance

- AMI: Ubuntu 24.04. Type: `t2.micro` or `t3.micro`.
- Security group: SSH (22) from your IP only, and TCP 5000 from anywhere.
- Advanced details:
  - **IAM instance profile:** the role from step 1.
  - **User data:** paste `deploy/user-data.sh`. It runs once on first boot: it installs Docker and the AWS CLI, clones this repo and starts the app.
- After 3–5 minutes, open `http://<public-ip>:5000`.
- If something failed, check `/var/log/cloud-init-output.log` on the instance.

### 3. Backups to S3

- Copy `deploy/backup.sh` to `/home/ubuntu/backup.sh` on the instance, set `BUCKET`, and run `chmod +x`.
- Test it once: `~/backup.sh`
- Schedule it with **Systems Manager → State Manager**:
  - Document: `AWS-RunShellScript`
  - Command: `sudo -u ubuntu /home/ubuntu/backup.sh`
  - Schedule: `cron(0 2 * * ? *)` (daily at 02:00 UTC)

### 4. Restore from S3

```bash
cd ~/UpTime-Monitor
aws s3 cp s3://<bucket>/backups/<file>.db ./restore.db
docker compose stop
docker compose cp ./restore.db web:/data/uptime.db
docker compose start
```

- `stop` keeps the data volume. Don't use `down -v`, because it deletes the volume.
