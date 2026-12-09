# Assignment 3: Jenkins CI/CD on AWS EC2 (Notes App: Flask + MySQL)

## Project structure
```
devops-a3/
├── app/                  # Web application
│   ├── app.py            # Flask app (routes: /, /add, /health)
│   ├── templates/index.html
│   ├── requirements.txt
│   └── Dockerfile        # App image
├── tests/                # Selenium tests
│   ├── test_app.py       # 3 test cases
│   ├── requirements.txt
│   └── Dockerfile        # Test image (Python + Chromium + ChromeDriver)
├── Jenkinsfile           # Declarative pipeline (5 stages)
├── .flake8               # Lint rules
└── .gitignore
```

**Application:** A "Notes" app. The user types a note and it is saved to a **MySQL 8**
database running in a separate container. `/health` runs `SELECT 1` on the DB, which
shows the app and DB containers can talk to each other.

---

## Step 1: Launch the EC2 instance
1. AWS Console → EC2 → **Launch instance**
2. AMI: **Amazon Linux 2023** (username: `ec2-user`)
3. Type: **t3.micro** (1 GB RAM, so you must add swap; see Step 2)
4. Key pair: create/download a `.pem`
5. Storage: **20 GB** gp3
6. Security group, inbound rules:
   | Port | Purpose |
   |------|---------|
   | 22   | SSH |
   | 8080 | Jenkins (GitHub webhook also uses this) |
   | 5000 | The deployed web app |
7. Connect: `ssh -i key.pem ec2-user@<EC2-PUBLIC-IP>`

📸 Screenshot: instance running and security group rules.

## Step 2: Install Java, Jenkins, Docker, Git (Amazon Linux 2023)
```bash
# 2 GB swap: needed on t3.micro (1 GB RAM)
sudo dd if=/dev/zero of=/swapfile bs=128M count=16
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile swap swap defaults 0 0' | sudo tee -a /etc/fstab

# Enlarge /tmp (on t3.micro it is only ~470 MB and Jenkins takes its node offline)
sudo mount -o remount,size=2G /tmp
echo 'tmpfs /tmp tmpfs defaults,size=2G 0 0' | sudo tee -a /etc/fstab

sudo dnf update -y
sudo dnf install -y java-21-amazon-corretto git docker

# Jenkins (LTS)
sudo curl -o /etc/yum.repos.d/jenkins.repo https://pkg.jenkins.io/redhat-stable/jenkins.repo
sudo rpm --import https://pkg.jenkins.io/redhat-stable/jenkins.io-2023.key
sudo dnf install -y jenkins

# Start Docker, give Jenkins permission to use it, start Jenkins
sudo systemctl enable --now docker
sudo usermod -aG docker jenkins
sudo usermod -aG docker ec2-user
sudo systemctl enable --now jenkins
```
> If the Jenkins key URL fails, check https://pkg.jenkins.io/redhat-stable/ for the current key.

Check: `free -h` (shows 2G swap), `java -version`, `docker --version`,
`sudo -u jenkins docker ps` (must not give permission denied), `systemctl status jenkins`.

## Step 3: Initial Jenkins setup
1. Open `http://<EC2-IP>:8080`
2. Password: `sudo cat /var/lib/jenkins/secrets/initialAdminPassword`
3. **Install suggested plugins** → create admin user
4. **Manage Jenkins → System → Jenkins URL** = `http://<EC2-IP>:8080/` (needed so `BUILD_URL` works in the email)

## Step 4: Install the required plugins
Manage Jenkins → Plugins → Available:
- **Git**, **GitHub** (webhook trigger)
- **Pipeline**
- **Docker Pipeline** (`docker.image().inside`, `docker.build`)
- **Email Extension** (`emailext`)
- **JUnit** (test report in the UI)
- **Warnings Next Generation** (shows lint results via `recordIssues`)

Restart Jenkins afterwards.

## Step 5: Configure email (Gmail example)
1. On your Google account: turn on 2-Step Verification, then create an **App Password** (16 characters).
2. Manage Jenkins → **Credentials** → Global → Add → *Username with password*:
   username = your Gmail, password = app password, ID = `gmail-smtp`
3. Manage Jenkins → **System**:
   - *System Admin e-mail address*: your Gmail
   - **Extended E-mail Notification**: SMTP server `smtp.gmail.com`, port `465`,
     Advanced → credentials `gmail-smtp`, tick **Use SSL**. Default content type: HTML.
   - (Optional) the basic **E-mail Notification** section → "Test configuration" to send a test mail.
4. In the `Jenkinsfile`, set `EMAIL_TO` to your email.

## Step 6: Push the code to GitHub
```bash
cd devops-a3
git init
git add .
git commit -m "Initial commit: Notes app + CI/CD pipeline"
git branch -M main
git remote add origin https://github.com/<you>/devops-a3.git
git push -u origin main
```
(If the repo is private, add a GitHub Personal Access Token as a Jenkins credential and select it in Step 7.)

## Step 7: Create the Pipeline job
1. Jenkins → **New Item** → name `notes-cicd` → **Pipeline**
2. **Build Triggers**: tick **GitHub hook trigger for GITScm polling**
3. **Pipeline**: *Definition* = **Pipeline script from SCM**, SCM = Git,
   repo URL = your GitHub URL, branch = `*/main`, Script Path = `Jenkinsfile`
4. Save → **Build Now** once. The first manual run registers the webhook trigger.

## Step 8: Configure the GitHub webhook
GitHub repo → **Settings → Webhooks → Add webhook**
- Payload URL: `http://<EC2-IP>:8080/github-webhook/` (the trailing slash is required)
- Content type: `application/json`
- Event: **Just the push event** → Add

A green tick under "Recent Deliveries" means it works. Now make a small change, `git push`, and the build should start without you clicking anything.

📸 Screenshot: webhook page with green tick, and the build log line "Started by GitHub push".

## Step 9: What each stage does

| Stage | What happens | Plugins / tools |
|---|---|---|
| 1 Linting | `checkout scm` gets the code; flake8 runs in a `python:3.12-slim` container. Syntax errors **fail** the build; style issues are written to `reports/flake8-report.txt` and shown by `recordIssues` | Git, Docker Pipeline, Warnings NG |
| 2 Build | Creates a venv, `pip install -r requirements.txt`, `compileall`, then imports the app to confirm the build works | Docker Pipeline |
| 3 Deploy | `docker.build` creates the app image; creates network `notes-net`; runs `mysql:8.0` and the app as separate containers; the app finds the DB by the name `notes-db`; `curl /health` on port 5000 confirms it is reachable **and** connected to the DB | Docker |
| 4 Selenium | Builds the test image (Chromium + ChromeDriver + pytest), runs it on the same network against `http://notes-app:5000`, writes `test-reports/report.xml` (JUnit XML); `junit` publishes it | Docker, JUnit |
| 5 Email | The `post { always { } }` block archives the reports as artifacts and sends an email with build number, status and URL, with `report.xml` attached, on **success and failure** | Email Extension |

**Why email is in `post { always }` and not in a normal stage:** if an earlier stage fails, Jenkins skips the remaining stages, so an email stage would never run on failure. A `post { always }` block always runs, which covers the "success and failure" requirement.

### Selenium test cases
1. **TC1 `test_home_page_loads`**: page title, heading, input box and button are present.
2. **TC2 `test_add_note_is_saved_in_database`**: adds a unique note, checks it appears, reloads the page, and checks it is still there (so it came from MySQL).
3. **TC3 `test_health_endpoint_reports_database_connected`**: `/health` shows `ok` and `connected`.

## Step 10: Demonstrate a failed build (for the email-on-failure screenshot)
Break a test on purpose, for example change `"Notes App"` to `"Wrong Title"` in TC1, then push.
The build fails in Stage 4, but `report.xml` is still created and emailed. Revert afterwards.

## Screenshots to put in your report
1. EC2 instance and security group
2. Jenkins dashboard and installed plugins
3. Email Extension configuration
4. GitHub repository with the files
5. GitHub webhook (green tick)
6. Pipeline job configuration (trigger + SCM)
7. Stage View, all 5 stages green
8. Console output of each stage (lint report, build, `/health` response, pytest output)
9. Warnings NG (flake8) results page
10. Test Result page (3 tests passed)
11. Archived artifacts (`report.xml`)
12. `docker ps` showing `notes-app` and `notes-db`
13. App in the browser at `http://<EC2-IP>:5000`
14. Success email and failure email, both with the attachment

## Troubleshooting
| Problem | Fix |
|---|---|
| `permission denied ... docker.sock` | `sudo usermod -aG docker jenkins && sudo systemctl restart jenkins` |
| Webhook delivers but no build | Tick "GitHub hook trigger" and run the job manually once; check the URL ends in `/github-webhook/` |
| `recordIssues` not found | Install the Warnings Next Generation plugin |
| Email not sent | Use a Gmail App Password (not your normal password), port 465 + SSL; check the console output for emailext errors |
| `BUILD_URL` empty in the email | Set the Jenkins URL in Manage Jenkins → System |
| Builds slow or killed | t3.micro is short on RAM. Check the swap is on (`free -h`) |
| Build stuck on "Waiting for next available executor" / node offline | /tmp is too small. Run the `/tmp` remount from Step 2, or go to Manage Jenkins → Nodes → Built-In Node and click "Bring this node back online" |
| App unhealthy | `docker logs notes-app` / `docker logs notes-db` |
