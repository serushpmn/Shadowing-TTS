# Troubleshooting

| Symptom | Recovery |
|---|---|
| Python environment missing | Complete the application environment steps in installation.md before CPU setup. |
| Production UI missing or old | Run `npm.cmd ci` then `npm.cmd run build`. |
| Already running / port 8000 occupied | Use the existing window or stop the other server. Do not kill processes by name. |
| Docker CLI missing | Install/configure Docker Desktop or select native CPU mode. |
| Docker unavailable | Start Docker Desktop with Linux containers; verify `docker info` and `docker compose version`. |
| Docker image missing | Provision with `docker compose pull speech`; launcher startup deliberately does not pull images. |
| Speech service unavailable | Verify engine mode and loopback URL, inspect the launcher console, repair CPU setup if needed, then Refresh voices. |
| Engine readiness timeout | Allow model loading, inspect memory/free space, and check `/health/ready` on port 7860. Editing and saved playback can continue. |
| Voice unavailable | Refresh the catalog and choose a served voice. No substitution is made. |
| Generation timeout or interruption | Wait for any remote inference to finish. Reopen the project and retry selected or all sentences; valid matching clips are reused. |
| Database startup failure | Stop all instances. Preserve the complete data folder, including WAL files. Restore a known good stopped backup; never delete the database to silence an error. |
| Missing audio | Regenerate the affected sentence. Export refuses incomplete or checksum-invalid clips. |
| Storage failure | Check write permissions and free space. Retain the data folder; retry after fixing storage. |
| Deleted accidentally | Open Saved projects → Trash → Restore. Permanent deletion cannot be undone. |
| Cleanup is busy | Wait for generation/export to finish, then retry. Cleanup protects database-registered assets, including trash and history. |
| Permanent deletion fails | Stop playback, check file permissions, then retry. The tombstone remains, but files removed before failure require regeneration after restore. |

Do not expose the API or inference service to your LAN. Do not paste private text
into diagnostic issue reports. API logs redact request bodies; upstream engine
output and tracebacks have not been comprehensively certified for redaction.
