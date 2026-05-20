from typing import Any, Dict, List


def build_recommendations(issues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for it in issues:
        topic = it.get("topic", "")
        sev = it.get("severity", "P2")
        count = it.get("count", 0)
        share = it.get("share", 0.0)

        mapped = _map_topic_to_actions(topic)
        for rec in mapped:
            out.append(
                {
                    "type": rec["type"],
                    "priority": sev,
                    "action": rec["action"],
                    "expected_impact": rec["expected_impact"],
                    "linked_topics": [topic] if topic else [],
                    "evidence": {"topic": topic, "count": count, "share": share},
                }
            )

    out.sort(key=lambda x: (x["priority"], -(x["evidence"]["count"] or 0)))
    return out[:8]


def _map_topic_to_actions(topic: str) -> List[Dict[str, str]]:
    t = (topic or "").lower()
    if "size" in t or "fit" in t:
        return [
            {
                "type": "listing",
                "action": "补充尺码建议与对照表，并在图片/五点中强调“偏小/偏紧/适用脚码范围”。",
                "expected_impact": "降低预期不一致导致的低星与退货风险。",
            },
            {
                "type": "manufacturing",
                "action": "复核尺码标准与弹力范围，优先排查是否存在批次偏差。",
                "expected_impact": "减少因尺寸不稳定引发的差评集中。",
            },
        ]
    if "durability" in t or "thin" in t:
        return [
            {
                "type": "manufacturing",
                "action": "检查面料克重、缝合与硅胶点耐久，针对“薄/破洞/不耐穿”做工艺加固或材料升级。",
                "expected_impact": "降低 1-2 星差评占比，提升长期口碑。",
            },
            {
                "type": "risk",
                "action": "若差评集中在单一变体或近期时间段，优先排查批次问题并考虑暂缓该变体补货。",
                "expected_impact": "止血，防止评分被连续拉低。",
            },
        ]
    if "grip" in t or "non-slip" in t:
        return [
            {
                "type": "manufacturing",
                "action": "针对“防滑不足/硅胶点脱落”检查硅胶点配方与附着工艺，确认洗涤后的耐久表现。",
                "expected_impact": "提升核心卖点一致性，减少功能性差评。",
            },
            {
                "type": "listing",
                "action": "在页面明确适用场景（瑜伽/普拉提/家用）与地面材质，减少错误场景预期。",
                "expected_impact": "减少因场景不匹配导致的低星。",
            },
        ]
    if "material" in t or "quality" in t:
        return [
            {
                "type": "sourcing",
                "action": "补充关键质量指标（面料成分、克重、弹性）并建立抽检点，优先对低星批次追溯供应商。",
                "expected_impact": "降低质量波动带来的评分不稳定。",
            }
        ]
    if "smell" in t:
        return [
            {
                "type": "manufacturing",
                "action": "排查染色/硅胶工艺残留气味，增加通风与清洗流程，并在包装前做气味抽检。",
                "expected_impact": "减少“异味”类强负反馈。",
            }
        ]
    return [
        {
            "type": "listing",
            "action": "根据差评主题补齐 FAQ/图片与五点描述，确保用户预期与真实体验一致。",
            "expected_impact": "降低信息不对称带来的低星。",
        }
    ]

