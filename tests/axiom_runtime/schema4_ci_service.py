"""Read-only admission of the dedicated disposable schema4 service before DDL."""


def require_isolated_service(db):
    if ((db.info.host, db.info.port) != ('127.0.0.1', 5433)
            or not 170000 <= db.info.server_version < 180000
            or db.execute("SELECT current_database(),current_user,rolsuper FROM pg_roles "
                          "WHERE rolname=current_user").fetchone() != ('axiom_test', 'postgres', True)):
        raise RuntimeError('schema4_ci_setup_endpoint_refused')
    profile = db.execute("SELECT current_setting('cluster_name'), current_setting('autovacuum'), "
                         "current_setting('fsync'), current_setting('synchronous_commit')").fetchone()
    if profile != ('axiom_schema4_syn', 'off', 'on', 'on'):
        raise RuntimeError('schema4_ci_service_profile_refused')
