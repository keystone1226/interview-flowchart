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
        for item in transcript[-40:]  # last 40 utterances for context
    )
    current_state = json.dumps(current_flowchart, ensure_ascii=False, indent=2)

    user_message = (
        f"Current flowchart state:\n{current_state}\n\n"
        f"Interview transcript:\n{transcript_text}\n\n"
        "Update the flowchart based on the latest information and return complete JSON only."
    )

    try:
        async with client.messages.stream(
            model="claude-opus-4-6",
            max_tokens=4096,
            thinking={"type": "adaptive"},
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_message}],
        ) as stream:
            final_message = await stream.get_final_message()

        text_content = next(
            (block.text for block in final_message.content if block.type == "text"),
            None,
        )
        if not text_content:
            return current_flowchart

        # Extract JSON object from response (Claude might include surrounding text)
        json_match = re.search(r"\{[\s\S]*\}", text_content)
        if json_match:
            parsed = json.loads(json_match.group())
            if isinstance(parsed.get("nodes"), list) and isinstance(
                parsed.get("edges"), list
            ):
                return parsed

        return current_flowchart

    except json.JSONDecodeError as e:
        print(f"[claude_service] JSON parse error: {e}")
        return current_flowchart
    except Exception as e:
        print(f"[claude_service] API error: {e}")
        return current_flowchart
