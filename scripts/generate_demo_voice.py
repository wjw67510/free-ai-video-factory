from pathlib import Path
import asyncio
import edge_tts

TEXT = "历史反复提醒我们，看起来繁荣，不代表真正安全。风险往往藏在过度集中的地方：收入、客户或资源如果只依赖一个来源，一旦外部变化，影响就会被放大。更稳妥的做法，是建立多个支撑点：保留备用储蓄，培养可迁移的技能，准备替代方案，并定期复盘。真正的安全感，不是永远顺风，而是环境改变时，你仍然有余地调整方向。"
async def main():
    Path("output").mkdir(exist_ok=True)
    await edge_tts.Communicate(TEXT, "zh-CN-YunxiNeural", rate="+2%", volume="+0%").save("output/demo-narration.mp3")
asyncio.run(main())
