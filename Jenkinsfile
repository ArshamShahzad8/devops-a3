// CSC336 Assignment 3 - CI/CD pipeline for the Notes app (Flask + MySQL)
pipeline {
    agent any

    // Triggered automatically by the GitHub webhook on every push
    triggers {
        githubPush()
    }

    options {
        skipDefaultCheckout(true)   // we check out explicitly in Stage 1
        buildDiscarder(logRotator(numToKeepStr: '10'))
    }

    environment {
        APP_IMAGE     = "notes-app:${BUILD_NUMBER}"
        TEST_IMAGE    = "notes-selenium-tests:${BUILD_NUMBER}"
        NETWORK       = "notes-net"
        DB_CONTAINER  = "notes-db"
        APP_CONTAINER = "notes-app"
        APP_PORT      = "5000"
        DB_NAME       = "notesdb"
        DB_USER       = "notes"
        DB_PASSWORD   = "notespass"
        DB_ROOT_PASS  = "rootpass"
        EMAIL_TO      = "arshamshahzad4@gmail.com"
    }

    stages {

        stage('Stage 1: Code Linting') {
            steps {
                // Fetch source code from GitHub
                checkout scm

                script {
                    docker.image('python:3.12-slim').inside {
                        sh '''
                            python -m venv .venv-lint
                            . .venv-lint/bin/activate
                            pip install --no-cache-dir --quiet flake8
                            mkdir -p reports

                            echo "== Checking for syntax errors / undefined names (fails build) =="
                            flake8 app tests --count --select=E9,F63,F7,F82 --show-source --statistics

                            echo "== Full style report (does not fail build) =="
                            flake8 app tests --exit-zero --output-file=reports/flake8-report.txt
                            cat reports/flake8-report.txt
                            echo "Total lint issues: $(wc -l < reports/flake8-report.txt)"
                        '''
                    }
                }
            }
            post {
                always {
                    // Warnings Next Generation plugin shows the lint results in the UI
                    recordIssues(tools: [flake8(pattern: 'reports/flake8-report.txt')])
                }
            }
        }

        stage('Stage 2: Code Build') {
            steps {
                script {
                    docker.image('python:3.12-slim').inside {
                        sh '''
                            python -m venv .venv
                            . .venv/bin/activate
                            pip install --no-cache-dir -r app/requirements.txt
                            python -m compileall -q app
                            SKIP_DB_INIT=1 python -c "import sys; sys.path.insert(0, 'app'); import app; print('Build OK: app imports successfully')"
                        '''
                    }
                }
            }
        }

        stage('Stage 3: Containerized Deployment') {
            steps {
                script {
                    // Build the application image (Docker Pipeline plugin)
                    docker.build(env.APP_IMAGE, 'app')
                }
                sh '''
                    # Shared network so containers can reach each other by name
                    docker network inspect "$NETWORK" >/dev/null 2>&1 || docker network create "$NETWORK"

                    # Remove old containers from a previous build
                    docker rm -f "$APP_CONTAINER" "$DB_CONTAINER" 2>/dev/null || true

                    # Database server in its own container
                    docker run -d --name "$DB_CONTAINER" --network "$NETWORK" \
                        -e MYSQL_ROOT_PASSWORD="$DB_ROOT_PASS" \
                        -e MYSQL_DATABASE="$DB_NAME" \
                        -e MYSQL_USER="$DB_USER" \
                        -e MYSQL_PASSWORD="$DB_PASSWORD" \
                        -v notes-db-data:/var/lib/mysql \
                        mysql:8.0

                    echo "Waiting for MySQL..."
                    for i in $(seq 1 40); do
                        if docker exec "$DB_CONTAINER" mysqladmin ping -h localhost -u"$DB_USER" -p"$DB_PASSWORD" --silent; then
                            echo "MySQL is up"; break
                        fi
                        sleep 3
                    done

                    # Application container, connected to the DB by container name
                    docker run -d --name "$APP_CONTAINER" --network "$NETWORK" \
                        -p "$APP_PORT:5000" \
                        -e DB_HOST="$DB_CONTAINER" \
                        -e DB_NAME="$DB_NAME" \
                        -e DB_USER="$DB_USER" \
                        -e DB_PASSWORD="$DB_PASSWORD" \
                        "$APP_IMAGE"

                    # Verify the app is reachable on its port AND can talk to the DB
                    for i in $(seq 1 30); do
                        if curl -fs "http://localhost:$APP_PORT/health"; then
                            echo ""
                            echo "Application is accessible on port $APP_PORT and connected to DB"
                            exit 0
                        fi
                        sleep 3
                    done
                    echo "Application did not become healthy"
                    docker logs "$APP_CONTAINER"
                    exit 1
                '''
            }
        }

        stage('Stage 4: Containerized Selenium Testing') {
            steps {
                sh '''
                    docker build -t "$TEST_IMAGE" tests
                    rm -rf test-reports && mkdir -p test-reports

                    docker run --rm --network "$NETWORK" --shm-size=1g \
                        -u "$(id -u):$(id -g)" -e HOME=/tmp \
                        -e APP_URL="http://$APP_CONTAINER:5000" \
                        -v "$WORKSPACE/test-reports:/reports" \
                        "$TEST_IMAGE"
                '''
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'test-reports/report.xml'
                }
            }
        }
    }

    // Stage 5: Email Notification - runs for BOTH success and failure
    post {
        always {
            archiveArtifacts artifacts: 'test-reports/*.xml, reports/*.txt',
                             allowEmptyArchive: true, fingerprint: true

            emailext(
                to: "${EMAIL_TO}",
                subject: "Jenkins Build #${env.BUILD_NUMBER} - ${currentBuild.currentResult}: ${env.JOB_NAME}",
                mimeType: 'text/html',
                attachmentsPattern: 'test-reports/report.xml',
                body: """
                    <h2>CI/CD Pipeline Finished</h2>
                    <p><b>Job:</b> ${env.JOB_NAME}</p>
                    <p><b>Build Number:</b> ${env.BUILD_NUMBER}</p>
                    <p><b>Status:</b> ${currentBuild.currentResult}</p>
                    <p><b>Build URL:</b> <a href="${env.BUILD_URL}">${env.BUILD_URL}</a></p>
                    <p>The Selenium test report (report.xml, JUnit format) is attached.</p>
                """
            )
        }
    }
}
