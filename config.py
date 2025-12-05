class UserConfig:
    server = None
    database = None
    username = None
    password = None
    port = '1433'
    driver = '{ODBC Driver 17 for SQL Server}'
    trust_cert = 'yes'

    @staticmethod
    def get_connection_string():
        return (
            f"DRIVER={UserConfig.driver};"
            f"SERVER={UserConfig.server},{UserConfig.port};"
            f"DATABASE={UserConfig.database};"
            f"UID={UserConfig.username};"
            f"PWD={UserConfig.password};"
            f"TrustServerCertificate={UserConfig.trust_cert};"
        )