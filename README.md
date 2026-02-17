# Speech-to-Text Lambda

AWS Lambda function that accepts base64-encoded audio, transcribes it using AWS Transcribe, and returns the text.

## API

**POST** with JSON body:

```json
{
  "audio_b64": "<base64-encoded audio>",
  "content_type": "audio/webm"
}
```

**Response:**

```json
{"text": "transcribed text here"}
```

## Lambda Configuration

- **Runtime:** Python 3.12
- **Handler:** `lambda_function.lambda_handler`
- **Timeout:** At least 90 seconds (the function polls Transcribe for up to 60s)
- **Memory:** 128 MB is sufficient

## IAM Permissions

The Lambda execution role needs the following policy:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "s3:PutObject",
        "s3:GetObject",
        "s3:DeleteObject"
      ],
      "Resource": "arn:aws:s3:::dec-chatbot-voice-043309328117-ca-central-1/*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "transcribe:StartTranscriptionJob",
        "transcribe:GetTranscriptionJob",
        "transcribe:DeleteTranscriptionJob"
      ],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "logs:CreateLogGroup",
        "logs:CreateLogStream",
        "logs:PutLogEvents"
      ],
      "Resource": "arn:aws:logs:*:*:*"
    }
  ]
}
```

**Note:** AWS Transcribe also needs read access to the S3 bucket. This is handled automatically by the Transcribe service role as long as the bucket does not have a restrictive bucket policy blocking it. If you use a bucket policy, add an allow for the `transcribe.amazonaws.com` service principal on `s3:GetObject`.

## Deployment (SAM)

### Prerequisites

- [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html)
- AWS credentials configured (`aws configure`)
- The S3 bucket `dec-chatbot-voice-043309328117-ca-central-1` must already exist

### Deploy

```bash
cd speech-to-text-lambda
chmod +x deploy.sh
./deploy.sh
```

This runs `sam build && sam deploy --guided`. On first deploy, SAM will prompt for:
- Stack name (e.g. `speech-to-text`)
- AWS region (use `ca-central-1` to match the S3 bucket)
- Confirm changeset creation

After deployment, the stack outputs the API Gateway endpoint URL (`SttEndpoint`).

### Manual deploy (without SAM)

```bash
zip lambda.zip lambda_function.py
aws lambda update-function-code --function-name <name> --zip-file fileb://lambda.zip
```

## Wiring to the Chat Backend

After deploying the stack:

1. Copy the `SttEndpoint` value from the stack outputs (e.g. `https://abc123.execute-api.ca-central-1.amazonaws.com/stt`)
2. Set it as the `STT_ENDPOINT` environment variable on the backend deployment:
   ```bash
   kubectl set env deployment/chat-backend-app STT_ENDPOINT=https://abc123.execute-api.ca-central-1.amazonaws.com/stt
   ```
   Or update the `chat-backend-app` ConfigMap and restart the pod.
3. Ensure `python-multipart` is installed in the backend container image. The `/stt` endpoint uses FastAPI's `UploadFile = File(...)` which requires this package. Without it, audio uploads will fail with a 500 error.
