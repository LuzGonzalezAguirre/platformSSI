# Tooling Storage Proxy — phase 1

Windows-native diagnostic service. Run under a Windows account authorized to access the two configured UNC directories. Only the server-configured roots are probed; callers cannot supply paths. The bearer secret must be unique, private and at least 32 characters. Never commit .env.

This phase provides authenticated GET /health and GET /storage/diagnostics. It does not transfer production files and is not yet connected to Django. Existing local Docker volumes remain unchanged.

Install with a Python virtual environment and requirements.txt. Run locally with python -m uvicorn main:app --host 127.0.0.1 --port 8003. Before later Docker integration, restrict firewall access to the backend host/network and configure transport security as appropriate. Do not expose the proxy publicly.

Run python -m unittest test_storage -v.
