# Fake Review Detection System - AWS Deployment

## 🚀 Quick Start

### Local Testing (Before AWS)
```bash
docker build -t fake-review-detector:latest .
docker run -p 8501:8501 fake-review-detector:latest
# Visit http://localhost:8501
```

### AWS EC2 Deployment (3 Easy Steps)

#### Step 1: Launch EC2 Instance
- AMI: Ubuntu 22.04 LTS or Amazon Linux 2
- Instance Type: **t3.medium or larger** (minimum 2GB RAM)
- Storage: 30GB minimum
- Security Group: Allow inbound on port **8501**

#### Step 2: SSH and Deploy
```bash
ssh -i your-key.pem ec2-user@YOUR_INSTANCE_IP

# Clone your repo or upload files
git clone <your-repo>
cd "Fake review detection system"

# Make deploy script executable
chmod +x deploy.sh

# Run deployment
./deploy.sh
```

#### Step 3: Access Application
Open browser: `http://YOUR_INSTANCE_IP:8501`

---

## 🔧 Fixed Issues for AWS

| Issue | Fix |
|-------|-----|
| **Port binding errors** | Added CORS/XSRF disabled, proper address binding |
| **Torch installation fails** | Pinned torch versions instead of `>=2.0.0` |
| **Model files not found** | Updated to use absolute paths (`APP_DIR`) |
| **Container OOM issues** | Added memory limits, healthcheck |
| **Can't access from EC2 IP** | Fixed Streamlit config: `enableCORS=false`, `address=0.0.0.0` |
| **Debugging impossible** | Added logging configuration |

---

## 📋 Files Updated/Created

| File | Changes |
|------|---------|
| **Dockerfile** | Added system deps, Streamlit config, healthcheck |
| **requirements.txt** | Pinned torch versions for stability |
| **.streamlit/config.toml** | EC2-ready server configuration |
| **app.py** | Added logging, absolute paths, error handling |
| **.dockerignore** | Optimize Docker build |
| **docker-compose.yml** | For local development |
| **deploy.sh** | One-command AWS deployment |
| **AWS_DEPLOYMENT_GUIDE.md** | Detailed deployment guide |
| **README.md** | This file |

---

## 🐛 Troubleshooting

### Container won't start
```bash
docker logs fake-review-app
```

### Port 8501 already in use
```bash
sudo lsof -i :8501
sudo kill -9 <PID>
docker start fake-review-app
```

### Can't access from EC2 IP
- Check Security Group allows port 8501 inbound
- Wait 30+ seconds for Streamlit to fully initialize
- Check: `curl http://localhost:8501/_stcore/health`

### Memory issues
```bash
# Check memory usage
docker stats fake-review-app

# Stop and increase memory
docker stop fake-review-app
docker rm fake-review-app
docker run -d --name fake-review-app -p 8501:8501 --memory 4g fake-review-detector:latest
```

### Model files missing
Ensure these files exist in app directory:
- `fake_review_model.pkl`
- `yolov8n.pt` (optional)
- `text_embeddings.npy` (optional)

---

## 📊 Docker Commands

```bash
# Build
docker build -t fake-review-detector:latest .

# Run
docker run -d -p 8501:8501 --name fake-review-app fake-review-detector:latest

# Logs
docker logs -f fake-review-app

# Stats
docker stats fake-review-app

# Stop/Start
docker stop fake-review-app
docker start fake-review-app

# Remove
docker stop fake-review-app
docker rm fake-review-app
```

---

## 🚀 Production Setup (Optional)

### AWS Application Load Balancer
1. Create ALB in AWS Console
2. Target group: EC2 instance, port 8501
3. Health check path: `/_stcore/health`
4. Security group: Allow ALB to EC2

### Auto Scaling
1. Create AMI from configured EC2
2. Launch Template from AMI
3. Auto Scaling Group: min 2, max 5 instances
4. Attach to Load Balancer

---

## ✅ Verification

```bash
# Container running?
docker ps | grep fake-review-app

# Health check
curl http://localhost:8501/_stcore/health

# Logs show all loaded?
docker logs fake-review-app | grep "successfully"
```

---

## 📝 Notes

- **Memory**: Allocate 2GB minimum for the container
- **Logs**: Check `docker logs -f fake-review-app` for real-time debugging
- **Updates**: To update, stop container, pull latest code, rebuild, and restart
- **Persistence**: Use AWS S3 or EBS volume for model/data persistence
- **Cost**: t3.medium ~$0.0416/hour, scale based on usage

---

**Need Help?** Check AWS_DEPLOYMENT_GUIDE.md for detailed setup instructions.
"# Fake-Review-Detection" 
