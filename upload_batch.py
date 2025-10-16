from helpers.notion_uploader import upload_to_notion
import os
import json
import re
from anthropic import Anthropic
from dotenv import load_dotenv
from pathlib import Path
from datetime import datetime


def sanitize_custom_id(filename: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "-", filename)[:64]


def parse_newsletter_date(date_str: str) -> str:
    for fmt in ("%Y-%m-%d_%H-%M-%S", "%Y:%m:%d %H:%M:%S"):
        try:
            dt = datetime.strptime(date_str, fmt)
            return dt.strftime("%Y. %m. %d")
        except ValueError:
            continue
    return date_str


# 📌 환경변수 불러오기
load_dotenv()
api_key = os.getenv("ANTHROPIC_API_KEY")
anthropic = Anthropic(api_key=api_key)

# 📁 경로 정의
RAW_DIR = Path("/Users/hojun/내 드라이브/Newsletters/raw")

DEFAULT_UPLOAD_COUNT = 100  # 기본 업로드 파일 수. 필요시 이 값을 수정하세요.


# 📤 n개 파일을 Claude에 배치 업로드
def upload_files_to_claude_batch(n: int = 100):
    all_files = sorted(
        RAW_DIR.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True
    )
    max_n = min(n, 100)
    selected_files = all_files[:max_n]

    requests = []
    system_content = (
        "너는 한국어 뉴스레터 정리 전문가야. 아래 내용을 YAML 메타데이터와 마크다운 본문으로 구분된 문서로 변환해.\n\n"
        "출력 포맷:\n"
        "---\n"
        'title: "(제목)"\n'
        "- title 항목의 값에 콜론(:)이 포함되어 있다면 하이픈(-)으로 변환하여 YAML 파싱 오류를 방지할 것.\n"
        "date: (날짜)\n"
        'source_url: "(뉴스레터 원문 URL, 반드시 JSON의 source_url을 그대로 사용할 것)"\n'
        "category: \n(이 항목은 빈 칸으로 두되, Claude가 자동으로 채우지 않도록 요청할 것)\n"
        "tags: [관련키워드,쉼표로구분]\n"
        "---\n\n"
        "# (제목)\n\n"
        "(뉴스레터의 중요한 맥락과 사례별 상세 내용은 최대한 보존해서 작성할 것. 불필요한 삭제/단순 요약 금지)\n\n"
        "## 사례 정리\n"
        "각 사례는 아래 형식으로 정리하라. 뉴스레터 본문에 포함된 '더보기' 링크는 반드시 ➡️ [더보기](JSON의 실제 URL) 형태로 포함하고, 링크는 단축하거나 수정하지 말고 원본 그대로 사용할 것. 더보기 링크가 없는 사례는 링크 없이 작성하되, 반드시 사례 내용은 구체적으로 작성할 것.\n\n"
        "## (사례명)\n"
        "- 사례 내용(뉴스레터 본문에서 중요한 내용과 맥락을 삭제하지 않고 상세히 보존할 것)\n"
        "- ➡️ [더보기](해당 사례의 더보기 원문 링크)\n\n"
        "(... 사례 개수만큼 반복)\n\n"
        "## 간추린 뉴스\n"
        "- 뉴스레터에 간추린 뉴스 항목이 있다면 중요 맥락을 삭제하지 않고 정리하되, 간결성을 유지할 것.\n\n"
        "조건:\n"
        "- 뉴스레터의 핵심 내용과 흐름을 유지하고, 중요 사례의 구체성을 해치지 않도록 할 것.\n"
        "- 소스 URL, 더보기 링크는 반드시 JSON에 포함된 URL을 그대로 사용해 오타나 단축 없이 삽입할 것.\n"
        "- 영어는 자연스러운 한국어로 번역할 것.\n"
        "- 표, 강조(**)를 적절히 사용해 가독성을 높이고 필요 시 ## 소제목으로 구분할 것.\n"
    )
    for file in selected_files:
        print(f"📄 Preparing file: {file.name}")
        with open(file, "r", encoding="utf-8") as f:
            data = json.load(f)

        content = data.get("content", "")
        subject = data.get("subject", "")
        date = data.get("date", "")
        date = parse_newsletter_date(date)

        messages = [
            {
                "role": "user",
                "content": f"title: {subject}\ndate: {date}\n\n{content}".replace(
                    "*", "\\*"
                )
                .replace("_", "\\_")
                .replace("`", "\\`"),
            },
        ]

        requests.append(
            {
                "custom_id": sanitize_custom_id(file.stem),
                "params": {
                    "model": "claude-3-5-haiku-20241022",
                    "max_tokens": 3000,
                    "temperature": 0.4,
                    "system": system_content,
                    "messages": messages,
                },
            }
        )
    print("⏳ Sending batch upload request...")
    print(f"🗂 Total files to upload: {len(selected_files)}")
    print(f"📎 First file preview:\n{messages[0]['content'][:300]}...\n")

    batch = anthropic.messages.batches.create(requests=requests)
    print(f"✅ Batch created successfully. ID: {batch.id}")

    # ✅ 배치 정보 저장
    with open("last_batch.json", "w", encoding="utf-8") as f:
        json.dump(
            {"batch_id": batch.id, "file_names": [f.stem for f in selected_files]},
            f,
            indent=2,
            ensure_ascii=False,
        )
    print("📄 배치 정보 저장 완료: last_batch.json")

    # ✅ 업로드한 파일들 날짜별로 정리
    def move_uploaded_file(name):
        date_str = name.split("_")[0] if "_" in name else "unknown-date"
        target_dir = RAW_DIR.parent / "uploaded" / date_str
        target_dir.mkdir(parents=True, exist_ok=True)

        for ext in [".json", ".md"]:
            src = RAW_DIR / f"{name}{ext}"
            dst = target_dir / f"{name}{ext}"
            if src.exists():
                src.rename(dst)
                print(f"📦 이동 완료: {dst.name}")

    for name in [f.stem for f in selected_files]:
        move_uploaded_file(name)


def upload_single_file_to_claude(file_path: str):
    file = Path(file_path)
    if not file.exists():
        print(f"❌ 파일이 존재하지 않습니다: {file_path}")
        return

    with open(file, "r", encoding="utf-8") as f:
        data = json.load(f)

    content = data.get("content", "")
    subject = data.get("subject", "")
    date = data.get("date", "")
    date = parse_newsletter_date(date)

    system_content = (
        "너는 한국어 뉴스레터 정리 전문가야. 아래 내용을 YAML 메타데이터와 마크다운 본문으로 구분된 문서로 변환해.\n\n"
        "출력 포맷:\n"
        "---\n"
        'title: "(제목)"\n'
        "- title 항목의 값에 콜론(:)이 포함되어 있다면 하이픈(-)으로 변환하여 YAML 파싱 오류를 방지할 것.\n"
        'source_url: "(뉴스레터 원문 URL, 반드시 JSON의 source_url을 그대로 사용할 것)"\n'
        "date: (날짜)\n"
        "category: \n(이 항목은 빈 칸으로 두되, Claude가 자동으로 채우지 않도록 요청할 것)\n"
        "tags: [관련키워드,쉼표로구분]\n"
        "---\n\n"
        "# (제목)\n\n"
        "(뉴스레터의 중요한 맥락과 사례별 상세 내용은 최대한 보존해서 작성할 것. 불필요한 삭제/단순 요약 금지)\n\n"
        "## 사례 정리\n"
        "각 사례는 아래 형식으로 정리하라. 뉴스레터 본문에 포함된 '더보기' 링크는 반드시 ➡️ [더보기](JSON의 실제 URL) 형태로 포함하고, 링크는 단축하거나 수정하지 말고 원본 그대로 사용할 것. 더보기 링크가 없는 사례는 링크 없이 작성하되, 반드시 사례 내용은 구체적으로 작성할 것.\n\n"
        "## (사례명)\n"
        "- 사례 내용(뉴스레터 본문에서 중요한 내용과 맥락을 삭제하지 않고 상세히 보존할 것)\n"
        "- ➡️ [더보기](해당 사례의 더보기 원문 링크)\n\n"
        "(... 사례 개수만큼 반복)\n\n"
        "## 간추린 뉴스\n"
        "- 뉴스레터에 간추린 뉴스 항목이 있다면 중요 맥락을 삭제하지 않고 정리하되, 간결성을 유지할 것.\n\n"
        "조건:\n"
        "- 뉴스레터의 핵심 내용과 흐름을 유지하고, 중요 사례의 구체성을 해치지 않도록 할 것.\n"
        "- 소스 URL, 더보기 링크는 반드시 JSON에 포함된 URL을 그대로 사용해 오타나 단축 없이 삽입할 것.\n"
        "- 영어는 자연스러운 한국어로 번역할 것.\n"
        "- 표, 강조(**)를 적절히 사용해 가독성을 높이고 필요 시 ## 소제목으로 구분할 것.\n"
    )

    messages = [
        {
            "role": "user",
            "content": f"title: {subject}\ndate: {date}\n\n{content}".replace(
                "*", "\\*"
            )
            .replace("_", "\\_")
            .replace("`", "\\`"),
        }
    ]

    print(f"📄 Uploading file: {file.name}")
    batch = anthropic.messages.batches.create(
        requests=[
            {
                "custom_id": sanitize_custom_id(file.stem),
                "params": {
                    "model": "claude-3-5-haiku-20241022",
                    "max_tokens": 3000,
                    "temperature": 0.4,
                    "system": system_content,
                    "messages": messages,
                },
            }
        ]
    )
    print(f"✅ Batch created. ID: {batch.id}")

    # 선택적으로 단일 업로드 기록 저장
    with open("last_batch.json", "w", encoding="utf-8") as f:
        json.dump(
            {"batch_id": batch.id, "file_names": [file.stem]},
            f,
            indent=2,
            ensure_ascii=False,
        )
    print("📄 단일 업로드 기록 저장 완료: last_batch.json")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 2 and sys.argv[1] == "--file":
        file_path = sys.argv[2]
        upload_single_file_to_claude(file_path)
    else:
        n = int(sys.argv[1]) if len(sys.argv) > 1 else 100
        upload_files_to_claude_batch(n)

    import sys

    if len(sys.argv) > 1:
        target_files = sys.argv[1:]
    else:
        target_files = [
            os.path.join("results_md", f)
            for f in os.listdir("results_md")
            if f.endswith(".md")
        ]

    for file_path in target_files:
        file = os.path.basename(file_path)
        upload_to_notion(file_path)
        mark_as_uploaded(file)
