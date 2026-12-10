"""Tokens must keep validating when the Credential Manager publishes an ML-DSA key.

/certs lists the RSA key first and, once a post-quantum key is configured,
an AKP (ML-DSA) key after it. fss_utils before 1.8.0 parsed every key as RSA
and rejected all tokens, RS256 ones included, as soon as the second key
appeared. Once the Credential Manager switches jwt-algorithm, tokens are
signed with the ML-DSA key instead.
"""
import base64
import json
import os
import time
import unittest
from unittest import mock

import jwt
import requests
from cryptography.hazmat.primitives.asymmetric import rsa

from fabrictestbed.util.utils import Utils

try:
    from cryptography.hazmat.primitives.asymmetric import mldsa as crypto_mldsa
    from fss_utils import mldsa
    MLDSA = mldsa.is_supported()
except ImportError:
    MLDSA = False

RSA_KID, PQ_KID = "rsa-kid", "pq-kid"


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def certs(keys):
    r = requests.Response()
    r.status_code = 200
    r._content = json.dumps({"keys": keys}).encode()
    return r


def claims():
    return {"sub": "user", "uuid": "u1", "email": "user@example.org",
            "projects": [{"uuid": "p1", "name": "Project"}], "exp": int(time.time()) + 600}


class PostQuantumKeysTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.rsa_jwk = dict(json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(cls.rsa_key.public_key())),
                           kid=RSA_KID, alg="RS256", use="sig")
        if MLDSA:
            cls.pq_key = crypto_mldsa.MLDSA65PrivateKey.generate()
            pub = cls.pq_key.public_key().public_bytes_raw()
        else:
            pub = os.urandom(1952)
        cls.pq_jwk = {"kty": "AKP", "alg": "ML-DSA-65", "kid": PQ_KID, "use": "sig", "pub": b64url(pub)}

    def decode(self, token, keys):
        with mock.patch("fss_utils.jwt_validate.requests.get", return_value=certs(keys)):
            return Utils.decode_token(cm_host="cm.invalid", token=token)

    def test_rs256_token_validates_beside_a_post_quantum_key(self):
        token = jwt.encode(claims(), self.rsa_key, algorithm="RS256", headers={"kid": RSA_KID})
        decoded = self.decode(token, [self.rsa_jwk, self.pq_jwk])
        self.assertEqual(decoded["uuid"], "u1")

    def test_rs256_token_validates_beside_a_key_of_an_unknown_type(self):
        token = jwt.encode(claims(), self.rsa_key, algorithm="RS256", headers={"kid": RSA_KID})
        unknown = {"kty": "FUTURE", "alg": "X-1", "kid": "future-kid", "use": "sig", "pub": "AAAA"}
        decoded = self.decode(token, [self.rsa_jwk, unknown])
        self.assertEqual(decoded["projects"][0]["uuid"], "p1")

    @unittest.skipUnless(MLDSA, "ML-DSA needs cryptography >= 48 built against OpenSSL >= 3.5")
    def test_ml_dsa_token_validates(self):
        token = jwt.encode(claims(), self.pq_key, algorithm="ML-DSA-65", headers={"kid": PQ_KID})
        decoded = self.decode(token, [self.rsa_jwk, self.pq_jwk])
        self.assertEqual(decoded["email"], "user@example.org")

    @unittest.skipUnless(MLDSA, "ML-DSA needs cryptography >= 48 built against OpenSSL >= 3.5")
    def test_ml_dsa_token_signed_with_another_key_is_rejected(self):
        other = crypto_mldsa.MLDSA65PrivateKey.generate()
        token = jwt.encode(claims(), other, algorithm="ML-DSA-65", headers={"kid": PQ_KID})
        with self.assertRaises(Exception):
            self.decode(token, [self.rsa_jwk, self.pq_jwk])
