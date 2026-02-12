import pathlib

import yaml


def get_config(cfg_path=pathlib.Path.home() / 'configs/s3/s3.yml') -> dict | None:
    try:
        with open(cfg_path, encoding='utf-8') as cfg_file:
            cfg = yaml.safe_load(cfg_file)
            return cfg
    except FileNotFoundError as e:
        print('Config file not found', e)
        return None
    except yaml.YAMLError as e:
        print('Error parsing YAML', e)
        return None
