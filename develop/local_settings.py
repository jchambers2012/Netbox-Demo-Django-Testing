LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
        },
    },
    "loggers": {
        "netbox": {
            "handlers": ["console"],
            "level": "DEBUG",
            "propagate": True,
        },
        "rocket_test.CloudTest": {
            "handlers": ["console"],
            "level": "DEBUG",
            "propagate": True,
        },
    },
}
