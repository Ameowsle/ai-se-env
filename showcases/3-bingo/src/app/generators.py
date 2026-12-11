# Implements: REQ-2, REQ-3, REQ-28
import secrets


class JoinCodeGenerator:
    ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    LENGTH = 6

    def generate(self, open_codes):
        used = {str(code).upper() for code in (open_codes or [])}

        for _ in range(1000):
            code = "".join(secrets.choice(self.ALPHABET) for _ in range(self.LENGTH))
            if code not in used:
                return code

        for _ in range(1000):
            code = "".join(secrets.choice(self.ALPHABET) for _ in range(8))
            if code not in used:
                return code

        raise RuntimeError("could not generate a unique join code")


class HostTokenGenerator:
    def generate(self):
        return secrets.token_urlsafe(32)
