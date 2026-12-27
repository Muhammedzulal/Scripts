import base64
import hashlib


class ShortCipher:

    def __init__(self, secret_key: str):
        # Gizli anahtardan sabit uzunlukta byte dizisi türetiyoruz
        self.key = hashlib.sha256(secret_key.encode()).digest()

    def encrypt(self, text: str) -> str:
        text_bytes = text.encode("utf-8")
        encrypted_bytes = bytearray()

        # XOR tabanlı hızlı ve geri döndürülebilir dönüştürme
        for i, byte in enumerate(text_bytes):
            key_byte = self.key[i % len(self.key)]
            encrypted_bytes.append(byte ^ key_byte)

        # Çıktıyı okunabilir (Base64) formata çevirip temizliyoruz
        b64 = base64.b64encode(bytes(encrypted_bytes)).decode("utf-8")
        # Özel karakterleri kaldırıp sadece harf ve rakam tutuyoruz
        clean_code = b64.replace("=", "").replace("+", "X").replace("/", "Y")
        return clean_code

    def decrypt(self, code: str) -> str:
        # Base64 padding'i tamamlıyoruz
        padding = 4 - (len(code) % 4)
        if padding != 4:
            code += "=" * padding

        b64 = code.replace("X", "+").replace("Y", "/")
        encrypted_bytes = base64.b64decode(b64)
        decrypted_bytes = bytearray()

        for i, byte in enumerate(encrypted_bytes):
            key_byte = self.key[i % len(self.key)]
            decrypted_bytes.append(byte ^ key_byte)

        return decrypted_bytes.decode("utf-8")


# --- KULLANIM ÖRNEĞİ ---

# Kendi özel gizli anahtarın (Bu anahtar şifreyi çözmek için şarttır)
cipher = ShortCipher(secret_key="my_super_secret_key")

# 1. Şifreleme
plain_text = "Hello"
encrypted_code = cipher.encrypt(plain_text)

print(f"Girdi Metni     : {plain_text}")
print(f"Şifreli Kod (8-10 hane): {encrypted_code}")

# 2. Şifreyi Çözme
decrypted_text = cipher.decrypt(encrypted_code)
print(f"Çözülen Metin   : {decrypted_text}")
