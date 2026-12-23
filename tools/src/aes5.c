/* Fast 5-round AES-128-CBC (Panasonic UPD-v2 AES-5) shared library for host tools. */
#include <stddef.h>
#include <stdint.h>

static const uint8_t SBOX[256] = {
    0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
    0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
    0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
    0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
    0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
    0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
    0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
    0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
    0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
    0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
    0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
    0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
    0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
    0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
    0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
    0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16,
};

static const uint8_t RCON[5] = { 0x01, 0x02, 0x04, 0x08, 0x10 };
static uint8_t  INV_SBOX[256];
static uint32_t Te0[256], Te1[256], Te2[256], Te3[256];
static uint32_t Td0[256], Td1[256], Td2[256], Td3[256];
static int      g_tables_ready = 0;

static uint8_t xtime(uint8_t a) { return (uint8_t)((a << 1) ^ ((a & 0x80u) ? 0x1bu : 0u)); }
static uint8_t gmul(uint8_t a, uint8_t b) {
    uint8_t r = 0;
    for (int i = 0; i < 8; ++i) {
        if (b & 1u) r ^= a;
        a = xtime(a);
        b >>= 1;
    }
    return r;
}

static void init_tables(void) {
    if (g_tables_ready) return;
    for (int i = 0; i < 256; ++i) INV_SBOX[SBOX[i]] = (uint8_t)i;
    for (int i = 0; i < 256; ++i) {
        uint8_t s = SBOX[i], s2 = xtime(s), s3 = (uint8_t)(s2 ^ s);
        Te0[i] = ((uint32_t)s2 << 24) | ((uint32_t)s << 16) | ((uint32_t)s << 8) | s3;
        Te1[i] = ((uint32_t)s3 << 24) | ((uint32_t)s2 << 16) | ((uint32_t)s << 8) | s;
        Te2[i] = ((uint32_t)s << 24) | ((uint32_t)s3 << 16) | ((uint32_t)s2 << 8) | s;
        Te3[i] = ((uint32_t)s << 24) | ((uint32_t)s << 16) | ((uint32_t)s3 << 8) | s2;

        uint8_t v = INV_SBOX[i];
        uint8_t e = gmul(v, 0x0e), b = gmul(v, 0x0b), d = gmul(v, 0x0d), n = gmul(v, 0x09);
        Td0[i] = ((uint32_t)e << 24) | ((uint32_t)n << 16) | ((uint32_t)d << 8) | b;
        Td1[i] = ((uint32_t)b << 24) | ((uint32_t)e << 16) | ((uint32_t)n << 8) | d;
        Td2[i] = ((uint32_t)d << 24) | ((uint32_t)b << 16) | ((uint32_t)e << 8) | n;
        Td3[i] = ((uint32_t)n << 24) | ((uint32_t)d << 16) | ((uint32_t)b << 8) | e;
    }
    g_tables_ready = 1;
}

static uint32_t load_be32(const uint8_t *p) {
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}
static void store_be32(uint8_t *p, uint32_t w) {
    p[0] = (uint8_t)(w >> 24); p[1] = (uint8_t)(w >> 16);
    p[2] = (uint8_t)(w >> 8);  p[3] = (uint8_t)w;
}

static uint32_t inv_mix_word(uint32_t w) {
    uint8_t b0 = (uint8_t)(w >> 24), b1 = (uint8_t)(w >> 16), b2 = (uint8_t)(w >> 8), b3 = (uint8_t)w;
    return ((uint32_t)(gmul(b0,14)^gmul(b1,11)^gmul(b2,13)^gmul(b3,9)) << 24) |
           ((uint32_t)(gmul(b0,9) ^gmul(b1,14)^gmul(b2,11)^gmul(b3,13)) << 16) |
           ((uint32_t)(gmul(b0,13)^gmul(b1,9) ^gmul(b2,14)^gmul(b3,11)) << 8) |
           ((uint32_t)(gmul(b0,11)^gmul(b1,13)^gmul(b2,9) ^gmul(b3,14)));
}

static void expand_enc5(const uint8_t key[16], uint32_t rk[24]) {
    for (int i = 0; i < 4; ++i) rk[i] = load_be32(key + i * 4);
    for (int r = 0; r < 5; ++r) {
        uint32_t t = rk[r * 4 + 3];
        t = ((uint32_t)SBOX[(t >> 16) & 0xff] << 24) |
            ((uint32_t)SBOX[(t >> 8) & 0xff] << 16) |
            ((uint32_t)SBOX[t & 0xff] << 8) |
            SBOX[(t >> 24) & 0xff];
        t ^= ((uint32_t)RCON[r] << 24);
        rk[(r + 1) * 4 + 0] = rk[r * 4 + 0] ^ t;
        rk[(r + 1) * 4 + 1] = rk[r * 4 + 1] ^ rk[(r + 1) * 4 + 0];
        rk[(r + 1) * 4 + 2] = rk[r * 4 + 2] ^ rk[(r + 1) * 4 + 1];
        rk[(r + 1) * 4 + 3] = rk[r * 4 + 3] ^ rk[(r + 1) * 4 + 2];
    }
}

void aes5_cbc_decrypt(const uint8_t key[16], const uint8_t iv[16],
                      const uint8_t *in, uint8_t *out, size_t len) {
    init_tables();
    uint32_t rk[24], drk[24];
    expand_enc5(key, rk);
    for (int i = 0; i < 4; ++i) drk[i] = rk[20 + i];
    for (int r = 1; r <= 4; ++r)
        for (int i = 0; i < 4; ++i) drk[r * 4 + i] = inv_mix_word(rk[(5 - r) * 4 + i]);
    for (int i = 0; i < 4; ++i) drk[20 + i] = rk[i];

    uint32_t p0 = load_be32(iv), p1 = load_be32(iv + 4), p2 = load_be32(iv + 8), p3 = load_be32(iv + 12);
    for (size_t off = 0; off < len; off += 16) {
        uint32_t c0 = load_be32(in + off), c1 = load_be32(in + off + 4),
                 c2 = load_be32(in + off + 8), c3 = load_be32(in + off + 12);
        uint32_t s0 = c0 ^ drk[0], s1 = c1 ^ drk[1], s2 = c2 ^ drk[2], s3 = c3 ^ drk[3];
        for (int r = 1; r <= 4; ++r) {
            int b = r * 4;
            uint32_t t0 = Td0[s0 >> 24] ^ Td1[(s3 >> 16) & 0xff] ^ Td2[(s2 >> 8) & 0xff] ^ Td3[s1 & 0xff] ^ drk[b];
            uint32_t t1 = Td0[s1 >> 24] ^ Td1[(s0 >> 16) & 0xff] ^ Td2[(s3 >> 8) & 0xff] ^ Td3[s2 & 0xff] ^ drk[b + 1];
            uint32_t t2 = Td0[s2 >> 24] ^ Td1[(s1 >> 16) & 0xff] ^ Td2[(s0 >> 8) & 0xff] ^ Td3[s3 & 0xff] ^ drk[b + 2];
            uint32_t t3 = Td0[s3 >> 24] ^ Td1[(s2 >> 16) & 0xff] ^ Td2[(s1 >> 8) & 0xff] ^ Td3[s0 & 0xff] ^ drk[b + 3];
            s0 = t0; s1 = t1; s2 = t2; s3 = t3;
        }
        store_be32(out + off,      (((uint32_t)INV_SBOX[s0 >> 24] << 24) | ((uint32_t)INV_SBOX[(s3 >> 16) & 0xff] << 16) | ((uint32_t)INV_SBOX[(s2 >> 8) & 0xff] << 8) | INV_SBOX[s1 & 0xff]) ^ drk[20] ^ p0);
        store_be32(out + off + 4,  (((uint32_t)INV_SBOX[s1 >> 24] << 24) | ((uint32_t)INV_SBOX[(s0 >> 16) & 0xff] << 16) | ((uint32_t)INV_SBOX[(s3 >> 8) & 0xff] << 8) | INV_SBOX[s2 & 0xff]) ^ drk[21] ^ p1);
        store_be32(out + off + 8,  (((uint32_t)INV_SBOX[s2 >> 24] << 24) | ((uint32_t)INV_SBOX[(s1 >> 16) & 0xff] << 16) | ((uint32_t)INV_SBOX[(s0 >> 8) & 0xff] << 8) | INV_SBOX[s3 & 0xff]) ^ drk[22] ^ p2);
        store_be32(out + off + 12, (((uint32_t)INV_SBOX[s3 >> 24] << 24) | ((uint32_t)INV_SBOX[(s2 >> 16) & 0xff] << 16) | ((uint32_t)INV_SBOX[(s1 >> 8) & 0xff] << 8) | INV_SBOX[s0 & 0xff]) ^ drk[23] ^ p3);
        p0 = c0; p1 = c1; p2 = c2; p3 = c3;
    }
}

void aes5_cbc_encrypt(const uint8_t key[16], const uint8_t iv[16],
                      const uint8_t *in, uint8_t *out, size_t len) {
    init_tables();
    uint32_t rk[24];
    expand_enc5(key, rk);

    uint32_t p0 = load_be32(iv), p1 = load_be32(iv + 4), p2 = load_be32(iv + 8), p3 = load_be32(iv + 12);
    for (size_t off = 0; off < len; off += 16) {
        uint32_t s0 = load_be32(in + off) ^ p0 ^ rk[0];
        uint32_t s1 = load_be32(in + off + 4) ^ p1 ^ rk[1];
        uint32_t s2 = load_be32(in + off + 8) ^ p2 ^ rk[2];
        uint32_t s3 = load_be32(in + off + 12) ^ p3 ^ rk[3];
        for (int r = 1; r <= 4; ++r) {
            int b = r * 4;
            uint32_t t0 = Te0[s0 >> 24] ^ Te1[(s1 >> 16) & 0xff] ^ Te2[(s2 >> 8) & 0xff] ^ Te3[s3 & 0xff] ^ rk[b];
            uint32_t t1 = Te0[s1 >> 24] ^ Te1[(s2 >> 16) & 0xff] ^ Te2[(s3 >> 8) & 0xff] ^ Te3[s0 & 0xff] ^ rk[b + 1];
            uint32_t t2 = Te0[s2 >> 24] ^ Te1[(s3 >> 16) & 0xff] ^ Te2[(s0 >> 8) & 0xff] ^ Te3[s1 & 0xff] ^ rk[b + 2];
            uint32_t t3 = Te0[s3 >> 24] ^ Te1[(s0 >> 16) & 0xff] ^ Te2[(s1 >> 8) & 0xff] ^ Te3[s2 & 0xff] ^ rk[b + 3];
            s0 = t0; s1 = t1; s2 = t2; s3 = t3;
        }
        p0 = (((uint32_t)SBOX[s0 >> 24] << 24) | ((uint32_t)SBOX[(s1 >> 16) & 0xff] << 16) | ((uint32_t)SBOX[(s2 >> 8) & 0xff] << 8) | SBOX[s3 & 0xff]) ^ rk[20];
        p1 = (((uint32_t)SBOX[s1 >> 24] << 24) | ((uint32_t)SBOX[(s2 >> 16) & 0xff] << 16) | ((uint32_t)SBOX[(s3 >> 8) & 0xff] << 8) | SBOX[s0 & 0xff]) ^ rk[21];
        p2 = (((uint32_t)SBOX[s2 >> 24] << 24) | ((uint32_t)SBOX[(s3 >> 16) & 0xff] << 16) | ((uint32_t)SBOX[(s0 >> 8) & 0xff] << 8) | SBOX[s1 & 0xff]) ^ rk[22];
        p3 = (((uint32_t)SBOX[s3 >> 24] << 24) | ((uint32_t)SBOX[(s0 >> 16) & 0xff] << 16) | ((uint32_t)SBOX[(s1 >> 8) & 0xff] << 8) | SBOX[s2 & 0xff]) ^ rk[23];
        store_be32(out + off, p0); store_be32(out + off + 4, p1);
        store_be32(out + off + 8, p2); store_be32(out + off + 12, p3);
    }
}
