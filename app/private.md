# Local workspace

The login page at `/` accepts the key from the private file identified by the installer. The default wiki is public on loopback. Keep the instance, its key files, database and backups outside the document root.

Run `php bin/console list` in the application directory to list operations. Use a scoped key file for private CLI operations. Browser sessions and service credentials have distinct authority. See the [application manual](manual/README.md) for role, session and recovery procedures.

For a separate deployment, review the access mode, listening address and rights of every article. A local approval never grants general redistribution rights.
