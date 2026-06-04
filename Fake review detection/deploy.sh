#!/bin/bash

# AWS EC2 Quick Deployment Script
# Usage: ./deploy.sh

set -e  # Exit on error

echo "=========================================="
echo "Fake Review Detection - AWS EC2 Deploy"
echo "=========================================="

# Check if Docker is installed
if ! command -v docker &> /dev/null; then
    echo "Docker not found. Installing Docker..."
    sudo yum update -y
    sudo amazon-linux-extras install docker -y
    sudo systemctl start docker
    sudo systemctl enable docker
    sudo usermod -aG docker $USER
    echo "Docker installed. Please log out and log back in, then run this script again."
    exit 0
fi

# Build Docker image
echo "Building Docker image..."
docker build -t fake-review-detector:latest .

# Check if container already running
if [ "$(docker ps -q -f name=fake-review-app)" ]; then
    echo "Stopping existing container..."
    docker stop fake-review-app
    docker rm fake-review-app
fi

# Run container
echo "Starting container..."
docker run -d \
  --name fake-review-app \
  -p 8501:8501 \
  --restart always \
  --memory 2g \
  fake-review-detector:latest

# Wait for container to start
echo "Waiting for container to start..."
sleep 5

# Check if container is running
if [ "$(docker ps -q -f name=fake-review-app)" ]; then
    echo ""
    echo "=========================================="
    echo "✅ Deployment Successful!"
    echo "=========================================="
    echo "Application running at: http://$(hostname -I | awk '{print $1}'):8501"
    echo ""
    echo "View logs: docker logs -f fake-review-app"
    echo "Stop app:  docker stop fake-review-app"
    echo "Start app: docker start fake-review-app"
else
    echo "❌ Container failed to start"
    docker logs fake-review-app
    exit 1
fi
