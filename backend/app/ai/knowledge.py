"""内置猫粪便健康知识库（RAG 检索源）。

内容为公开兽医常识的结构化整理，用于给 advice 生成提供依据、降低幻觉。
新增 / 修订条目只需在 KNOWLEDGE_BASE 中追加，RAG 索引会自动重建。
每条字段：id / title / tags / keywords / content / severity。
"""
from __future__ import annotations

from typing import Any, Dict, List

KNOWLEDGE_BASE: List[Dict[str, Any]] = [
    {
        "id": "normal",
        "title": "正常粪便",
        "tags": ["normal", "brown", "dark_brown"],
        "keywords": "正常 健康 棕色 深棕色 成形 分段 香肠状",
        "content": "健康猫粪便通常呈棕色至深棕色，成形、分段，类似香肠状，表面光滑略有光泽，质地密实但不坚硬，每日排便 1-2 次。若颜色性状长期稳定且精神食欲正常，一般无需担心。",
        "severity": "info",
    },
    {
        "id": "soft",
        "title": "软便",
        "tags": ["soft"],
        "keywords": "软便 不成形 稀软 糊状 应激 换粮 消化不良",
        "content": "软便指粪便不成形、呈糊状但仍能堆积。常见于换粮、应激、轻度消化不良或肠道寄生虫。建议换回原粮或采用 7 日过渡换粮，短期禁食 12 小时后喂易消化食物并补充益生菌；若持续超过 24-48 小时或伴精神萎靡，应就医。",
        "severity": "warning",
    },
    {
        "id": "liquid",
        "title": "水样腹泻",
        "tags": ["liquid"],
        "keywords": "腹泻 水样 液态 拉稀 脱水 病毒 细菌",
        "content": "水样便提示腹泻，可能由感染（猫瘟、冠状病毒、细菌）、寄生虫、食物不耐受或中毒引起。幼猫和老年猫易快速脱水。建议立即补充电解质水分，禁食 12-24 小时，若伴呕吐、血便、发热或精神差需尽快就医，持续超 24 小时务必就诊。",
        "severity": "critical",
    },
    {
        "id": "hard",
        "title": "干硬便秘",
        "tags": ["hard"],
        "keywords": "便秘 干硬 颗粒 排便困难 饮水不足 毛球",
        "content": "粪便干硬呈颗粒状或排便费力，提示便秘。常见于饮水不足、膳食纤维缺乏、毛球堆积、活动量少或巨结肠。建议增加饮水、湿粮比例与膳食纤维，化毛排毛；若超过 2 天未排便或伴呕吐、腹痛，需就医排查梗阻。",
        "severity": "warning",
    },
    {
        "id": "black",
        "title": "黑便（梅干样）",
        "tags": ["black"],
        "keywords": "黑便 黑色 柏油样 上消化道 出血 梅干",
        "content": "黑色柏油样便（梅干样）通常提示上消化道出血，血液经消化后变黑，常见于胃溃疡、异物划伤、肿瘤或凝血异常。这是需要重视的信号，建议尽快就医做血常规与影像检查，勿自行用止血药。",
        "severity": "critical",
    },
    {
        "id": "red",
        "title": "鲜血便",
        "tags": ["red", "blood"],
        "keywords": "血便 鲜血 红色 下消化道 肛裂 直肠",
        "content": "粪便表面或内部带鲜红色血液，多提示下消化道（结肠、直肠、肛门）出血，常见于便秘划伤、肛裂、结肠炎、寄生虫或息肉。若血量多、伴腹泻或精神差，应尽快就医；少量偶发可观察 1-2 次并记录。",
        "severity": "critical",
    },
    {
        "id": "yellow",
        "title": "黄色 / 橙色便",
        "tags": ["yellow"],
        "keywords": "黄色 橙色 肝胆 脂肪泻 胰腺 消化",
        "content": "黄色或橙色油腻粪便可见于肝胆问题（胆红素代谢异常）、胰腺外分泌不足导致的脂肪泻，或近期摄入含色素食物。若伴体重下降、食欲差或反复出现，建议就医检查肝功能与胰酶。",
        "severity": "warning",
    },
    {
        "id": "white",
        "title": "白色 / 灰白色便",
        "tags": ["white", "gray"],
        "keywords": "白色 灰白 陶土样 胆道 阻塞 胆汁",
        "content": "白色或陶土样粪便提示胆汁排入肠道受阻，可能由胆道梗阻、肝病或胰腺疾病引起，属于需要尽快就医的信号，常伴黄疸、食欲下降。",
        "severity": "critical",
    },
    {
        "id": "green",
        "title": "绿色便",
        "tags": ["green"],
        "keywords": "绿色 胆汁 饮食 草 炎症",
        "content": "绿色粪便多与饮食（食入草、绿叶、含色素食物）或胆汁排出过快有关，偶发且精神食欲正常可观察；若持续或伴腹泻、呕吐，需排查肠道炎症或肝胆问题。",
        "severity": "warning",
    },
    {
        "id": "mucus",
        "title": "粘液便",
        "tags": ["mucus"],
        "keywords": "粘液 肠粘膜 果冻样 炎症 结肠炎",
        "content": "粪便带果冻样或拉丝状粘液，提示肠道粘膜受刺激或炎症，常见于结肠炎、寄生虫感染、应激或食物不耐受。建议观察 24 小时，若伴血便、腹泻或精神差，及时就医做粪检。",
        "severity": "warning",
    },
    {
        "id": "blood_mucus",
        "title": "血 + 粘液便",
        "tags": ["blood", "mucus", "liquid"],
        "keywords": "血便 粘液 腹泻 结肠炎 寄生虫 感染",
        "content": "同时带血和粘液的腹泻常见于结肠炎、鞭虫/钩虫等寄生虫感染、细菌或病毒感染。建议尽快就医做粪便常规与血常规，幼猫需警惕传染病，期间注意补水防脱水。",
        "severity": "critical",
    },
    {
        "id": "general_care",
        "title": "日常护理建议",
        "tags": ["normal"],
        "keywords": "饮食 饮水 益生菌 观察 记录 排便 护理",
        "content": "日常应保证充足清洁饮水、稳定的主粮与过渡换粮，定期驱虫与接种疫苗，记录排便的颜色、性状与频率。发现异常先观察 12-24 小时，若异常持续、加重或伴精神食欲改变，及时带猫就医。",
        "severity": "info",
    },
]
