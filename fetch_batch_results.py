import os
import json
from anthropic import Anthropic
from dotenv import load_dotenv
from pathlib import Path

# 📌 환경변수 불러오기
load_dotenv()
api_key = os.getenv("ANTHROPIC_API_KEY")
if not api_key:
    raise EnvironmentError("ANTHROPIC_API_KEY 환경 변수가 설정되지 않았습니다.")

anthropic = Anthropic(api_key=api_key)

# 📁 저장 경로
CLEANED_FOLDER = Path(
    "/Users/hojun/Library/Mobile Documents/com~apple~CloudDocs/ami0bsidian/ami0bsidian/00. Inbox"
)

import sys

# 명령줄 인자로 배치 아이디 전달 시 해당 배치 사용
if len(sys.argv) > 1:
    raw_id = sys.argv[1]
    if raw_id.startswith("msgbatch_"):
        batch_id = raw_id
    elif raw_id.startswith("batch_id_msgbatch_"):
        batch_id = raw_id.replace("batch_id_", "")
    elif raw_id.startswith("batch_id_"):
        batch_id = raw_id.replace("batch_id_", "msgbatch_")
    else:
        batch_id = raw_id
    print(f"📦 명령줄 인자로 전달된 Batch ID 사용: {raw_id} → 실제 요청 ID: {batch_id}")
else:
    with open("last_batch.json", "r", encoding="utf-8") as f:
        batch_info = json.load(f)
    batch_id = batch_info["batch_id"]
    file_names = batch_info["file_names"]

print(f"📦 Batch ID: {batch_id} - 결과 수집 중...")

# ⏳ 배치 상태 확인
batch = anthropic.messages.batches.retrieve(batch_id)
if batch.model_dump().get("processing_status") != "ended":
    print(
        f"⚠️ 배치가 아직 완료되지 않았습니다. 현재 상태: {batch.model_dump().get('processing_status')}"
    )
    exit(1)

# 📥 메시지 결과 조회 및 결과 저장
import requests

response = requests.get(
    batch.model_dump()["results_url"],
    headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
)
response.raise_for_status()

lines = response.text.strip().split("\n")

for line in lines:
    result = json.loads(line)

    # Claude API에서 반환되는 구조에 맞게 파싱
    input_fn = result.get("custom_id")
    content = None
    try:
        content = "".join(
            [
                part["text"]
                for part in result["result"]["message"]["content"]
                if part["type"] == "text"
            ]
        )
    except Exception as e:
        print(f"⚠️ content 파싱 오류 ({input_fn}): {e}")

    # 디버그용 출력 추가
    print("\n==============================")
    print(f"🔎 custom_id: {input_fn}")
    if content:
        print(f"📜 content 일부: {content[:500]}...")
    else:
        print("📜 content 없음")
    print("==============================\n")

    if not input_fn:
        print(f"❌ custom_id 없음. 결과 객체에서 custom_id 필드가 없음.")
        continue

    if not content:
        print(f"❌ 결과 없음: {input_fn}")
        continue

    # 제목 추출: YAML에서 우선 추출, 없으면 첫 줄
    import re

    title_match = re.search(r'^title:\s*["“]?(.+?)["”]?$', content, re.MULTILINE)
    if title_match:
        title = title_match.group(1).strip()
    else:
        first_line = content.strip().split("\n")[0] if content else ""
        title = first_line.strip().lstrip("#-–—").strip() or "Untitled"
    print(f"📌 추출된 제목: '{title}'")

    # 파일명 안전화: 파일시스템 불가 문자 제거
    import re

    safe_title = re.sub(r"[\\/:*?\"<>|]", "", title)

    # 파일명 = 제목.md
    filename = f"{safe_title}.md"
    cleaned_path = CLEANED_FOLDER / filename

    with open(cleaned_path, "w", encoding="utf-8") as f:
        f.write(content)

    print(f"✅ 저장 완료: {filename}")
