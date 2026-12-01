# Tooling Storage Proxy

Windows-native diagnostic service. Run under a Windows account authorized to access the two configured UNC directories. Only the server-configured roots are probed; callers cannot supply paths. The bearer secret must be unique, private and at least 32 characters. Never commit .env.

Authenticated diagnostics, exclusive file upload, downloads, and revision begin/finish/abort are supported. Django selects local mounts or UNC storage according to Settings. UNC paths must match the roots in the proxy environment. Existing records retain their storage root. Keep previous roots available; this release supports one network root per storage type. No public file serving.

Install with a Python virtual environment and requirements.txt. Run locally with python -m uvicorn main:app --host 127.0.0.1 --port 8003. For Docker integration, restrict firewall access to the backend host/network and configure transport security as appropriate. Do not expose the proxy publicly.

Run python -m unittest test_storage -v.

Network snapshots use an operation marker until the database transaction commits. Do not manually delete a marked directory without reconciling it against database records. Network interruptions or process crashes can leave an incomplete marker or unreferenced file; the database and SMB share do not provide a distributed transaction. Reference images are stored with UUID filenames. Do not grant engineers direct share write access. Use separate test folders or verify there are no conflicting fixture codes before switching an environment to shared storage.
