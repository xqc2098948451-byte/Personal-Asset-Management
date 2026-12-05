"""Connection defaults shared by local rehearsals and the formal service."""


def loopback_database(name, user, password, port):
    return {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': name,
        'USER': user,
        'PASSWORD': password,
        'HOST': '127.0.0.1',
        'PORT': str(port),
        'OPTIONS': {
            'connect_timeout': 5,
            'options': '-c search_path=public -c lock_timeout=5000 -c statement_timeout=30000',
        },
    }
