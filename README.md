[![PyPI](https://img.shields.io/pypi/v/fabrictestbed?style=plastic)](https://pypi.org/project/fabrictestbed/)


# FABRIC TESTBED USER LIBRARY

FABRIC Python client library for managing testbed resources.

## Overview
This package supports User facing APIs for interacting with FABRIC testbed services.
- Tokens: Token management
- Slices: Slice management
- Slivers: Sliver management
- Resources: Resource management

**Note:** The CLI (`fabric-cli`) has moved to [fabrictestbed-extensions](https://github.com/fabric-testbed/fabrictestbed-extensions).

### API
`SliceManager` class implements the API supporting the operations listed above. Check example in Usage below.

## Requirements
Python 3.9+

### Post-quantum token signatures
The Credential Manager can publish a post-quantum (ML-DSA) signing key beside its RSA key, and later sign
FABRIC tokens with it. From 2.0.11 this library requires `fabric_fss_utils >= 1.8.0` and `cryptography >= 48`,
which validate tokens signed with either key. Earlier releases reject every token, RS256 ones included, once
the ML-DSA key is published, so upgrade before then:
```
$ pip install --upgrade fabrictestbed
```
An ML-DSA-65 signature makes a token about 4 KB larger. Anything of your own that passes the token on in an
`Authorization` header, or stores it, has to allow for that.

## Installation
```
$ pip install fabrictestbed
```

For development, install from GitHub:
```
$ pip install git+https://github.com/fabric-testbed/fabrictestbed.git
```

## Usage
User API supports token and orchestrator commands. Please refer to Jupyter Notebooks [here](https://github.com/fabric-testbed/jupyter-examples/tree/master/fabric_examples/beta_functionality) for examples.

### Configuration
The following environment variables can be set:
```
export FABRIC_ORCHESTRATOR_HOST=orchestrator.fabric-testbed.net
export FABRIC_CREDMGR_HOST=cm.fabric-testbed.net
export FABRIC_TOKEN_LOCATION=<location of the token file downloaded from the Portal>
export FABRIC_PROJECT_ID=<Project Id of the project for which resources are being provisioned>
```
