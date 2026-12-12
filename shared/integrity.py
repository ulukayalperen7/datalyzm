import base64
import binascii
import hashlib
import hmac
import json
from collections import OrderedDict
from time import monotonic


class AnalysisIntegrity:
    def __init__(self, secrets, secret_arn):
        self.secrets = secrets
        self.secret_arn = secret_arn
        self.cache = OrderedDict()

    def _key(self, version=None):
        cached = self.cache.get(version)
        if cached and cached[2] > monotonic():
            self.cache.move_to_end(version)
            return cached[:2]

        selector = {"VersionId": version} if version else {"VersionStage": "AWSCURRENT"}
        response = self.secrets.get_secret_value(SecretId=self.secret_arn, **selector)
        try:
            key = base64.b64decode(response["SecretString"], validate=True)
            if len(key) != 32:
                raise ValueError
        except (KeyError, ValueError, binascii.Error):
            raise RuntimeError("The analysis signing key must be 32 bytes in base64.") from None
        self.cache[version] = (key, response["VersionId"], monotonic() + 60)
        self.cache.move_to_end(version)
        if len(self.cache) > 16:
            self.cache.popitem(last=False)
        return key, response["VersionId"]

    @staticmethod
    def _signature(key, owner, dataset_id, result):
        content = json.dumps(["v1", owner, dataset_id, result], separators=(",", ":")).encode()
        return hmac.new(key, content, hashlib.sha256).hexdigest()

    def sign(self, owner, dataset_id, result):
        key, version = self._key()
        return {
            "analysis_json": result, "signature_version": version,
            "signature": self._signature(key, owner, dataset_id, result),
        }

    def verify(self, item):
        version, result, signature = (
            item.get("signature_version"), item.get("analysis_json"), item.get("signature")
        )
        if not all(isinstance(value, str) and value.isascii() for value in (version, signature)):
            return False
        if not isinstance(result, str):
            return False
        key, _ = self._key(version)
        expected = self._signature(key, item["owner"], item["id"], item["analysis_json"])
        return hmac.compare_digest(expected, signature)
