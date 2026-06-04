# AWS EC2 Deployment Guide - Fake Review Detection System

## Prerequisites
- AWS EC2 instance (t3.medium or larger recommended)
- Ubuntu 22.04 LTS or Amazon Linux 2
- Docker installed
- Git installed (optional)

## Step 1: Launch EC2 Instance

```bash
# Recommended settings:
- Instance Type: t3.medium (for 2GB+ RAM)
- Storage: 30GB minimum
- Security Group: Allow inbound traffic on port 8501
- Operating System: Ubuntu 22.04 LTS or Amazon Linux 2
```

## Step 2: SSH into EC2 Instance

```bash
ssh -i your-key.pem ec2-user@your-instance-public-ip
```

## Step 3: Install Docker

```bash
# Update system
sudo yum update -y

# Install Docker
sudo amazon-linux-extras install docker -y
# OR for Ubuntu:
# sudo apt-get install docker.io -y

# Start Docker service
sudo systemctl start docker
sudo systemctl enable docker

# Add user to docker group (avoid using sudo)
sudo usermod -aG docker $USER
newgrp docker
```

## Step 4: Deploy Application

```bash
# Clone or upload your application
git clone <your-repo-url> OR upload files via SCP

cd "Fake review detection system"

# Build Docker image
docker build -t fake-review-detector:latest .

# Run container
docker run -d \
  --name fake-review-app \
  -p 8501:8501 \
  --restart always \
  --memory 2g \
  fake-review-detector:latest
```

## Step 5: Verify Deployment

```bash
# Check container status
docker ps

# View logs
docker logs -f fake-review-app

# Test the application
curl http://localhost:8501/_stcore/health
```

## Step 6: Access Application

Visit: `http://your-instance-public-ip:8501`

## Troubleshooting

### Container won't start
```bash
docker logs fake-review-app
# Check for memory issues - increase instance size or add swap
```

### Port already in use
```bash
sudo lsof -i :8501
sudo kill -9 <PID>
```

### Streamlit connection refused
```bash
# Wait 30 seconds for container to fully start
# Check security group allows port 8501 inbound
# Verify EC2 instance IP and port are correct
```

### Out of memory errors
```bash
# Stop container
docker stop fake-review-app

# Increase memory allocation or use larger instance type
docker run -d \
  --name fake-review-app \
  -p 8501:8501 \
  --restart always \
  --memory 4g \
  fake-review-detector:latest
```

## Production Setup (Optional)

### Using AWS Application Load Balancer (ALB)

1. Create an ALB in AWS Console
2. Configure target group pointing to EC2 instance on port 8501
3. Set health check to `/_stcore/health`
4. Update EC2 Security Group to allow ALB traffic

### Using Auto Scaling

1. Create AMI from configured EC2 instance
2. Create Launch Template from AMI
3. Create Auto Scaling Group with minimum 2 instances
4. Attach to Load Balancer

## Monitoring

```bash
# Monitor container resources
docker stats fake-review-app

# View application metrics (if integrated)
docker logs fake-review-app | tail -100
```

## Update Application

```bash
# Stop current container
docker stop fake-review-app
docker rm fake-review-app

# Pull latest code, rebuild, and run
git pull
docker build -t fake-review-detector:latest .
docker run -d \
  --name fake-review-app \
  -p 8501:8501 \
  --restart always \
  --memory 2g \
  fake-review-detector:latest
```
