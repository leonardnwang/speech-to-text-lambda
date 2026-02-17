import base64
import json
import time
import uuid
from urllib.parse import urlparse

import boto3

S3_BUCKET = "dec-chatbot-voice-043309328117-ca-central-1"
TRANSCRIBE_POLL_INTERVAL = 3
TRANSCRIBE_TIMEOUT = 60

s3 = boto3.client("s3")
transcribe = boto3.client("transcribe")


def lambda_handler(event, context):
    try:
        body = json.loads(event.get("body", "{}")) if isinstance(event.get("body"), str) else event
        audio_b64 = body.get("audio_b64")
        content_type = body.get("content_type", "audio/webm")

        if not audio_b64:
            return _response(400, {"error": "Missing required field: audio_b64"})

        # Determine file extension from content type
        ext = content_type.split("/")[-1] if "/" in content_type else "webm"
        try:
            audio_bytes = base64.b64decode(audio_b64, validate=True)
        except (base64.binascii.Error, ValueError) as e:
            return _response(400, {"error": f"Invalid base64 input: {e}"})

        if not audio_bytes:
            return _response(400, {"error": "Decoded audio is empty"})

        object_key = f"audio/{uuid.uuid4()}.{ext}"

        # Upload audio to S3
        s3.put_object(
            Bucket=S3_BUCKET,
            Key=object_key,
            Body=audio_bytes,
            ContentType=content_type,
        )

        # Start transcription job
        job_name = f"voice-{uuid.uuid4()}"
        media_uri = f"s3://{S3_BUCKET}/{object_key}"

        transcribe.start_transcription_job(
            TranscriptionJobName=job_name,
            Media={"MediaFileUri": media_uri},
            MediaFormat=ext,
            LanguageCode="en-US",
        )

        # Poll until complete or timeout
        elapsed = 0
        while elapsed < TRANSCRIBE_TIMEOUT:
            resp = transcribe.get_transcription_job(TranscriptionJobName=job_name)
            status = resp["TranscriptionJob"]["TranscriptionJobStatus"]

            if status == "COMPLETED":
                transcript_uri = resp["TranscriptionJob"]["Transcript"]["TranscriptFileUri"]
                text = _fetch_transcript(transcript_uri)
                _cleanup(job_name, object_key)
                return _response(200, {"text": text})

            if status == "FAILED":
                reason = resp["TranscriptionJob"].get("FailureReason", "Unknown error")
                _cleanup(job_name, object_key)
                return _response(500, {"error": f"Transcription failed: {reason}"})

            time.sleep(TRANSCRIBE_POLL_INTERVAL)
            elapsed += TRANSCRIBE_POLL_INTERVAL

        _cleanup(job_name, object_key)
        return _response(504, {"error": "Transcription timed out"})

    except Exception as e:
        return _response(500, {"error": str(e)})


def _fetch_transcript(transcript_uri):
    """Download the Transcribe output JSON and extract the transcript text."""
    parsed = urlparse(transcript_uri)
    # Transcribe output URIs use the bucket as the first path segment
    # Format: https://s3.<region>.amazonaws.com/<bucket>/<key>
    path_parts = parsed.path.lstrip("/").split("/", 1)
    bucket = path_parts[0]
    key = path_parts[1]

    obj = s3.get_object(Bucket=bucket, Key=key)
    result = json.loads(obj["Body"].read())
    return result["results"]["transcripts"][0]["transcript"]


def _cleanup(job_name, object_key):
    """Best-effort cleanup of the audio file and transcription job."""
    try:
        s3.delete_object(Bucket=S3_BUCKET, Key=object_key)
    except Exception:
        pass
    try:
        transcribe.delete_transcription_job(TranscriptionJobName=job_name)
    except Exception:
        pass


def _response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }
