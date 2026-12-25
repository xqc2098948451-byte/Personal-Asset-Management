import re
import unittest
from pathlib import Path


class CaddyTemplateTests(unittest.TestCase):
    template = (Path(__file__).resolve().parents[1] / "server" / "Caddyfile.in").read_text(encoding="utf-8")

    def test_release_and_security(self):
        self.assertCountEqual(re.findall(r"@[A-Z_0-9]+@", self.template),
                              ["@PUBLIC_IP@"] * 2 + ["@BIND_IPV4@", "@RELEASE_ROOT@"] + ["@API_PORT@"] * 2)
        for directive in ("X-Content-Type-Options nosniff", "X-Frame-Options DENY",
                          "Referrer-Policy same-origin", "Content-Security-Policy", "frame-ancestors 'none'"):
            self.assertIn(directive, self.template)

    def test_static_delivery_and_api_passthrough(self):
        config = " ".join(self.template.split())
        proxy = "reverse_proxy 127.0.0.1:@API_PORT@ { header_up X-Forwarded-Proto https }"
        self.assertEqual(config.count("encode "), 1)
        self.assertIn("route { @no_compress path /auth/* /alive/ handle @no_compress { " + proxy +
                      " } encode zstd gzip @api path /api/v1/* handle @api { " + proxy + " } handle @hashed {", config)
        self.assertIn("@hashed { path /assets/* }", config)
        self.assertIn('handle @hashed { header Cache-Control "public, max-age=31536000, immutable" file_server }', config)
        self.assertIn("@static_no_store { not path /api/v1/* /auth/* /alive/ /assets/* }", config)
        self.assertIn("header @static_no_store Cache-Control no-store", config)
        self.assertTrue(config.endswith("file_server } handle { try_files {path} /index.html file_server } } }"))
        self.assertEqual(config.count("Cache-Control"), 2)
        self.assertNotRegex(config, r"(?i)header_down|ETag|Vary")
