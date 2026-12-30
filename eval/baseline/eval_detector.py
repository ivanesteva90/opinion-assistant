import json
from typing import Dict, List

from detector import analyze_text


FIXTURES: List[Dict[str, str]] = [
    {
        "id": "med_human_1",
        "target": "Human-written",
        "text": (
            "A craniotomy is a major surgery where a section of the skull is temporarily removed to access the brain. "
            "This procedure may be needed to remove a tumor, clip an aneurysm, evacuate a hematoma, or reduce "
            "dangerous increases in intracranial pressure (ICP). After surgery, the brain is at risk for swelling, "
            "bleeding, and changes in blood flow. Because the skull is a closed space, even slight swelling can raise "
            "ICP quickly, so nursing care focuses on neurological checks, airway protection, and blood pressure control. "
            "Families are usually taught warning signs before discharge, including worsening headache, confusion, vomiting, "
            "or weakness, so they can seek urgent care if symptoms suddenly change."
        ),
    },
    {
        "id": "med_human_2",
        "target": "Human-written",
        "text": (
            "In my exam, the veteran reported neck pain since 2019 after field training. MRI from 2021 shows "
            "mild C5-C6 degenerative changes without cord compression. These findings support chronic cervical strain "
            "with intermittent radicular symptoms. Strength was largely preserved, but right-arm paresthesia increased "
            "after prolonged standing and repetitive overhead activity. The service treatment records note repeated neck "
            "complaints during duty periods, and follow-up notes after separation show continuity of symptoms. Taken "
            "together, the timeline and objective imaging support persistent, function-limiting cervical pathology "
            "rather than an isolated temporary flare."
        ),
    },
    {
        "id": "legal_human_1",
        "target": "Human-written",
        "text": (
            "It is at least as likely as not (>=50% probability) that the current lumbar condition is related "
            "to documented in-service back strain episodes from 2017 and 2018. The entrance exam did not document a "
            "pre-existing lumbar diagnosis, and service records show recurrent treatment visits for low back pain during "
            "physically demanding assignments. Post-service imaging identified degenerative changes within a clinically "
            "reasonable timeframe, and subsequent records show ongoing symptoms with activity limitation. The chronology "
            "is internally consistent and does not show a clear alternative non-service trigger with stronger evidentiary "
            "support than the in-service pattern."
        ),
    },
    {
        "id": "ai_generic_1",
        "target": "AI-generated",
        "text": (
            "In conclusion, modern systems are essential for achieving sustainable success. Furthermore, organizations "
            "can leverage these solutions to optimize operations, enhance collaboration, and maximize outcomes. "
            "Additionally, teams can implement standardized workflows in order to improve productivity across departments. "
            "It is important to note that a comprehensive strategy plays a key role in long-term growth. "
            "Ultimately, this approach enables stakeholders to align priorities, monitor performance, and maintain "
            "consistent progress in today's rapidly evolving environment, ensuring scalable value creation at every stage."
        ),
    },
    {
        "id": "ai_generic_2",
        "target": "AI-generated",
        "text": (
            "It is important to note that a comprehensive approach plays a key role in long-term performance. "
            "Additionally, stakeholders can benefit from scalable processes in order to improve efficiency. "
            "Moreover, organizations can leverage integrated frameworks to streamline communication, reduce friction, "
            "and support informed decision-making. With regard to implementation, teams should adopt adaptable practices "
            "that are aligned with strategic objectives and measurable outcomes. In conclusion, a unified methodology "
            "ensures sustainable development, enhances resilience, and provides a reliable pathway toward continued "
            "improvement in complex operational contexts."
        ),
    },
    {
        "id": "human_casual_1",
        "target": "Human-written",
        "text": (
            "I got home late, made coffee, and honestly forgot my laptop in the car. "
            "Then I ran back downstairs, tripped on the mat, and laughed because it was ridiculous. "
            "I was already tired, so I just sat for a minute and texted my sister about the whole mess. "
            "She replied with a meme, which made it even funnier, and by then the stress was gone. "
            "The night ended with me finishing the report anyway, just slower than planned, but at least I actually "
            "remembered where I parked this time."
        ),
    },
    {
        "id": "mixed_refined_1",
        "target": "Human-written & AI-refined",
        "text": (
            "I drafted this note quickly, but then cleaned it up for readability. The symptoms started in 2020, "
            "and MRI findings in 2022 suggest mild progression; however, overall function remains stable. "
            "Originally my wording was rough and repetitive, so I revised transitions and sentence flow to make the "
            "timeline clearer for review. The key facts did not change: pain onset, imaging dates, and activity triggers "
            "are the same as in the initial version. The final paragraph sounds more polished, but the clinical meaning "
            "and level of certainty are still consistent with the source note."
        ),
    },
]


def normalize_label(label: str) -> str:
    if label.startswith("AI-generated"):
        return "AI-generated"
    if label == "Human-written & AI-refined":
        return "Human-written & AI-refined"
    if label == "Human-written":
        return "Human-written"
    return label


def run_eval() -> Dict:
    rows = []
    correct = 0
    for item in FIXTURES:
        result = analyze_text(item["text"])
        pred = normalize_label(result["label"])
        target = item["target"]
        is_correct = pred == target or (target == "Human-written" and pred in {"Human-written", "Human-written & AI-refined"})
        if is_correct:
            correct += 1

        rows.append(
            {
                "id": item["id"],
                "target": target,
                "pred": pred,
                "score": result["score"],
                "confidence": result.get("confidence"),
                "domain": result.get("signals", {}).get("domain"),
                "classes": result.get("classes"),
                "ok": is_correct,
            }
        )

    accuracy = round(correct / max(1, len(FIXTURES)), 3)
    return {"accuracy": accuracy, "count": len(FIXTURES), "results": rows}


def main() -> None:
    print(json.dumps(run_eval(), indent=2))


if __name__ == "__main__":
    main()
