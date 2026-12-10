"""
Configuration utilities for Brainlife.io apps.
"""

import json
import sys

from .report_utils import add_info_to_product, create_product_json


def convert_parameters_to_None(config):
    """Convert parameters whose value is "" into None.

    Parameters
    ----------
    config: dict
        Dictionary containing all the parameters of the App.

    Returns
    -------
    config: dict 
        Dictionary with parameters converted to None where needed.   
    """
    # Convert all "" to None when the App runs on BL
    tmp = dict((k, None) for k, v in config.items() if v == "")
    config.update(tmp)
    return config


def define_kwargs(config):
    """Define kwargs for the mne functions used by the App.

    Parameters
    ----------
    config: dict
        Dictionary containing all the parameters of the App.

    Returns
    -------
    config: dict
        Dictionary containing all the parameters to apply the mne function.
    """ 
    # Delete keys values in config.json when the App is executed on Brainlife
    brainlife_keys = ['_app', '_tid', '_inputs', '_outputs', '_rule']
    
    for key in brainlife_keys:
        if key in config:
            del config[key]
    
    return config


def load_config(config_path='config.json'):
    """Load and preprocess configuration file.
    
    Parameters
    ----------
    config_path : str
        Path to the configuration file.
        
    Returns
    -------
    config : dict
        Processed configuration dictionary.
    """
    with open(config_path, 'r') as config_f:
        config = json.load(config_f)
    
    # Apply standard preprocessing
    config = convert_parameters_to_None(config)
    config = define_kwargs(config)
    
    return config

def require_config_keys(config, keys):
    """Ensure required config keys are present and non-None, or exit cleanly.

    Missing or None-valued required keys are common config bugs (typo'd key
    name, an optional-looking UI field that's actually required). Rather than
    letting a bare `config['key']` raise an uncaught KeyError, this writes a
    warning to product.json and exits so the failure is visible on
    Brainlife.io instead of showing up only in a stack trace in the logs.

    Parameters
    ----------
    config : dict
        The loaded configuration dictionary (as returned by load_config()).
    keys : list of str
        Config keys that must be present and not None.

    Raises
    ------
    SystemExit
        If any key in `keys` is missing or None. Writes product.json with an
        'error' message, prints the same message to stderr (the job's .err
        file, where a failed job is looked at first) and exits with status 1.
    """
    missing = [k for k in keys if config.get(k) is None]
    if missing:
        message = f"Missing required config parameter(s): {', '.join(missing)}"
        product_items = []
        add_info_to_product(product_items, message, 'error')
        create_product_json(product_items)
        print(f"ERROR: {message}", file=sys.stderr, flush=True)
        sys.exit(1)


def get_inputs_names(config_path='config.json'):
    """Extract input identifiers (tags and datatype_tags) from config file.
    
    This function reads the raw config.json file (before preprocessing) to extract
    the _inputs metadata which contains tags and datatype_tags for each input.
    
    Parameters
    ----------
    config_path : str
        Path to the configuration file.
        
    Returns
    -------
    inputs_info : list of dict
        List of dictionaries containing input metadata. Each dict has keys:
        - 'tags': list of tags for the input
        - 'datatype_tags': list of datatype tags for the input
        - 'meta': metadata including subject information
        - 'id': input id (usually 'raw')
    """
    with open(config_path, 'r') as config_f:
        config = json.load(config_f)
    
    # Extract _inputs if it exists
    if '_inputs' in config:
        inputs_info = config['_inputs']
        return inputs_info
    else:
        return []