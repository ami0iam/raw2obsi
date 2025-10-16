import os
from dotenv import load_dotenv
import shutil
from pathlib import Path
import json

load_dotenv()

# 📁 경로 정의
RAW_DIR = Path(os.getenv("RAW_DIR"))
UPLOADED_BASE_DIR = Path(os.getenv("UPLOADED_BASE_DIR"))
LAST_BATCH_PATH = Path("last_batch.json")


def move_uploaded_files_by_date():
    if not LAST_BATCH_PATH.exists():
        print("❗last_batch.json이 없습니다.")
        return

    # 🔍 last_batch.json 불러오기
    with open(LAST_BATCH_PATH, "r", encoding="utf-8") as f:
        batch_info = json.load(f)
        file_names = batch_info.get("file_names", [])

    for name in file_names:
        # ⏱ 날짜 추출 (파일 이름에서 날짜만)
        # ex: "2025-06-23_07-52-27-234---" → "2025-06-23"
        date_str = name.split("_")[0] if "_" in name else "unknown-date"
        target_dir = UPLOADED_BASE_DIR / date_str
        target_dir.mkdir(parents=True, exist_ok=True)

        for ext in [".json", ".md"]:
            src = RAW_DIR / f"{name}{ext}"
            dst = target_dir / f"{name}{ext}"

            if src.exists():
                shutil.move(str(src), str(dst))
                print(f"✅ 이동 완료: {dst.name}")
            else:
                print(f"⚠️ 파일 없음: {src.name}")


if __name__ == "__main__":
    move_uploaded_files_by_date()
