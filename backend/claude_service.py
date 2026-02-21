import json
import re
import anthropic

client = anthropic.AsyncAnthropic()

SYSTEM_PROMPT = """당신은 인터뷰 대화에서 프로세스 순서도를 추출하는 전문가입니다.

인터뷰 전사 내용을 분석하여 설명된 프로세스나 워크플로우를 나타내는 구조화된 순서도를 추출하세요.
새로운 정보가 들어오면 기존 순서도를 점진적으로 업데이트하세요.

모든 label과 description은 반드시 한국어로 작성하세요.

추가 텍스트 없이 정확히 다음 형식의 유효한 JSON만 반환하세요:
{
  "nodes": [
    {
      "id": "n1",
      "label": "2-5 단어 라벨",
      "description": "이 단계에 대한 자세한 설명",
      "type": "start|process|decision|end"
    }
  ],
  "edges": [
    {
      "id": "e1",
      "from": "n1",
      "to": "n2",
      "label": ""
    }
  ]
}

노드 타입 가이드:
- "start": 프로세스의 시작점 (한 번만 사용)
- "end": 최종 출력 또는 종료 지점 (각 종료 분기에 한 번씩 사용)
- "process": 일반적인 동작 또는 단계
- "decision": 조건이 있는 분기점 (만약/경우/선택)

중요 규칙:
- 노드 라벨은 짧게: 최대 2-5 단어
- 사용자가 확인하거나 계속할 때 기존 노드 ID를 유지하세요 — ID를 재할당하지 마세요
- 화자가 단계를 수정하거나 구체화하면 노드 내용을 수정하세요
- 새로운 단계가 언급되면 노드와 엣지를 추가하세요
- 화자가 명시적으로 잘못되었다고 하면 노드/엣지를 삭제하세요
- 전사 내용이 아직 명확한 프로세스를 설명하지 않으면 {"nodes": [], "edges": []}를 반환하세요
- 엣지는 반드시 유효한 노드 ID를 참조해야 합니다
"""


async def extract_flowchart(transcript: list, current_flowchart: dict) -> dict:
    """Call Claude to extract/update flowchart from interview transcript."""
    transcript_text = "\n".join(
        f"{item['role'].upper()}: {item['text']}"
        for item in transcript[-20:]  # last 20 utterances for context
    )
    current_state = json.dumps(current_flowchart, ensure_ascii=False)

    user_message = (
        f"Current flowchart:\n{current_state}\n\n"
        f"Transcript:\n{transcript_text}\n\n"
        "Return updated flowchart JSON only."
    )

    print(f"[claude] Calling API — transcript lines: {len(transcript)}, current nodes: {len(current_flowchart.get('nodes', []))}")

    try:
        response = await client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_message}],
        )

        text_content = next(
            (block.text for block in response.content if block.type == "text"),
            None,
        )
        print(f"[claude] Raw response: {text_content!r}")

        if not text_content:
            print("[claude] No text content in response")
            return current_flowchart

        # Extract JSON object from response (Claude might include surrounding text)
        json_match = re.search(r"\{[\s\S]*\}", text_content)
        if json_match:
            parsed = json.loads(json_match.group())
            if isinstance(parsed.get("nodes"), list) and isinstance(
                parsed.get("edges"), list
            ):
                print(f"[claude] OK — nodes: {len(parsed['nodes'])}, edges: {len(parsed['edges'])}")
                return parsed
            else:
                print(f"[claude] Parsed JSON missing nodes/edges: {parsed}")
        else:
            print(f"[claude] No JSON object found in response")

        return current_flowchart

    except json.JSONDecodeError as e:
        print(f"[claude] JSON parse error: {e}")
        return current_flowchart
    except Exception as e:
        print(f"[claude] API error ({type(e).__name__}): {e}")
        return current_flowchart
