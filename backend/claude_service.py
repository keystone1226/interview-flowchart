import json
import re
import anthropic

client = anthropic.AsyncAnthropic()

SYSTEM_PROMPT = """You are an expert at extracting process flowcharts from interview conversations.

Analyze the interview transcript and extract a structured flowchart representing the process or workflow being described.
Update the existing flowchart incrementally as new information arrives.

Return ONLY valid JSON with NO extra text, in exactly this format:
{
  "nodes": [
    {
      "id": "n1",
      "label": "2-5 word label",
      "description": "Detailed description of this step",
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

Node type guide:
- "start": The starting point of the process (use only once)
- "end": The final output or termination point (use once or for each terminal branch)
- "process": A regular action or step
- "decision": A branching point with conditions (if/when/either)

Important rules:
- Node labels must be SHORT: 2-5 words maximum
- PRESERVE existing node IDs when the user confirms or continues — do NOT reassign IDs
- MODIFY node content if the speaker corrects or refines a step
- ADD new nodes and edges as new steps are mentioned
- DELETE nodes/edges if the speaker explicitly says they were wrong
- If the transcript doesn't describe a clear process yet, return {"nodes": [], "edges": []}
- Ensure edges reference valid node IDs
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
