#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成仿真 Unity 项目，用于验证 guid_migrate.py。
包含：正常引用、重复 GUID(DUPLICATE_DEF)、孤儿 GUID(ORPHAN)、已有的标准 32-hex GUID。
"""
import os
import random
import string

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_project", "Assets")
ALPHA = string.ascii_letters + string.digits + "+/"


def gen_old():  # 41 字符 Base64 风格（匹配默认 OLD_GUID_PATTERN）
    return "".join(random.choice(ALPHA) for _ in range(41))


def gen_std():  # 32 hex（标准 Unity GUID）
    return "".join(random.choice("0123456789abcdef") for _ in range(32))


def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


# 生成 GUID
G1, G2, G3, G4, G5, G6, G7 = (gen_old() for _ in range(7))
G_SHADER = gen_std()  # 已有的标准 GUID（应被排除、不改动、不冲突）

# 1) 材质 M1 + meta（引用内置 shader G_SHADER，标准 32-hex）
write(ROOT + "/A/M1.mat", f"%YAML 1.1\nm_Shader: {{fileID: 4800000, guid: {G_SHADER}, type: 3}}\n")
write(ROOT + "/A/M1.mat.meta", f"fileFormatVersion: 2\nguid: {G1}\n")
# 2) 材质 M2 + meta
write(ROOT + "/A/M2.mat", f"%YAML 1.1\nm_Shader: {{fileID: 4800000, guid: {G_SHADER}, type: 3}}\n")
write(ROOT + "/A/M2.mat.meta", f"fileFormatVersion: 2\nguid: {G2}\n")
# 3) 预制体 P1 + meta（引用 M1=G1, M2=G2）
write(ROOT + "/B/P1.prefab",
      f"%YAML 1.1\nm_Material: {{fileID: 2100000, guid: {G1}, type: 2}}\nfoo: {{fileID: 2100000, guid: {G2}, type: 2}}\n")
write(ROOT + "/B/P1.prefab.meta", f"fileFormatVersion: 2\nguid: {G3}\n")
# 4) 场景 S + meta（引用 M1=G1, P1=G3, 脚本=G5）
write(ROOT + "/C/S.unity",
      f"%YAML 1.1\nmat: {{fileID: 2100000, guid: {G1}, type: 2}}\n"
      f"prefab: {{fileID: 1000000, guid: {G3}, type: 3}}\n"
      f"script: {{fileID: 11500000, guid: {G5}, type: 3}}\n")
write(ROOT + "/C/S.unity.meta", f"fileFormatVersion: 2\nguid: {G4}\n")
# 5) 脚本 meta（定义 G5）
write(ROOT + "/C/MyScript.cs.meta", f"fileFormatVersion: 2\nguid: {G5}\n")
# 6) 重复 GUID：两个 .meta 用同一 G6（DUPLICATE_DEF）
write(ROOT + "/D/Dup1.prefab.meta", f"fileFormatVersion: 2\nguid: {G6}\n")
write(ROOT + "/D/Dup2.prefab.meta", f"fileFormatVersion: 2\nguid: {G6}\n")
# 7) 孤儿：引用 G7 但没有 G7.meta（ORPHAN）
write(ROOT + "/E/Orphan.asset", f"%YAML 1.1\nref: {{fileID: 2100000, guid: {G7}, type: 2}}\n")

print("已生成测试项目:", ROOT)
print("测试 GUID:")
for n, g in [("G1", G1), ("G2", G2), ("G3", G3), ("G4", G4), ("G5", G5),
             ("G6(dup)", G6), ("G7(orphan)", G7), ("G_SHADER(std)", G_SHADER)]:
    print(f"  {n}: {g}")
