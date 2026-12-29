"""Refresh the public skill descriptions independently of the evaluation items."""
import json
from pathlib import Path
import sys

def snapshot(root):
    cards = {}
    for path in sorted(root.glob("*/SKILL.md")):
        english = path.read_text().split("description: ", 1)[1].splitlines()[0].strip('"')
        chinese = (path.parent / "README.md").read_text().split("## 中文使用方法")[1].strip().splitlines()[0]
        cards[path.parent.name] = [english, chinese]
    return cards

if __name__ == "__main__":
    Path("data/cards.json").write_text(json.dumps(snapshot(Path(sys.argv[1])), indent=2, ensure_ascii=False)+"\n")
