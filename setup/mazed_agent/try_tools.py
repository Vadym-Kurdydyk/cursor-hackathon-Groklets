"""Manual check against a running War Room backend."""

import json

import backend_tools


def main() -> None:
    first = backend_tools.submit_feedback("make it pop")
    print(first)
    payload = json.loads(first)
    if not isinstance(payload, dict):
        return
    task_id = payload.get("id")
    if task_id:
        print(
            backend_tools.answer_question(
                task_id,
                "make the main hero button bigger and bright orange",
            )
        )
        print(backend_tools.get_task_status(task_id))
    if payload.get("question"):
        print("ok")


if __name__ == "__main__":
    main()
