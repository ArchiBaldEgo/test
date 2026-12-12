#!/usr/bin/env python3
"""
Скрипт для вытаскивания задач с dl.gsu.by через REST API.

Что берёт из API:
  - get-course-node  -> корневые ноды курса (задачи / теория)
  - get-node-tree    -> вложенное дерево папок и задач
  - get-node-tasks   -> список задач внутри конкретной папки

Использование:
  python3 main.py --course-id 123 --session-id "{2DA21836-...}"
  python3 main.py --course-id 123 --node-id 456 --flat        # только папка, без подпапок
  python3 main.py --course-id 123 --session-id "..." -o tasks.json

Session ID (DLSID) берётся из cookies браузера на dl.gsu.by
(devtools -> Application -> Cookies -> DLSID, с "Show URL-decoded").
"""

import argparse
import json
import sys
import urllib.error
import urllib.request

BASE_URL = "https://dl.gsu.by/restapi"
TIMEOUT = 30


def api_call(endpoint: str, payload: dict) -> dict:
    """POST-запрос к REST API dl.gsu.by. Возвращает JSON-ответ."""
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE_URL}/{endpoint}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        messages = {
            401: "Неавторизован — sessionId отсутствует или недействителен",
            403: "Доступ к запрошенному объекту запрещён",
            404: "Объект (папка/нода) с указанным NodeID не найден",
            500: "Внутренняя ошибка сервера",
        }
        detail = messages.get(e.code, f"HTTP {e.code}")
        sys.exit(f"Ошибка API [{endpoint}]: {detail}")
    except urllib.error.URLError as e:
        sys.exit(f"Не удалось подключиться к {BASE_URL}: {e.reason}")
    except json.JSONDecodeError:
        sys.exit(f"Ошибка API [{endpoint}]: сервер вернул не JSON")


def get_course_node(session_id: str, course_id: int) -> dict:
    """Корневые ноды курса: {'tasksRootId': ..., 'theoryRootId': ...}"""
    return api_call("get-course-node", {
        "sessionId": session_id,
        "courseId": course_id,
    })


def get_node_task_list(session_id: str, course_id: int, node_id: int) -> list:
    """Плоский список задач непосредственно внутри папки (без подпапок)."""
    resp = api_call("get-node-tasks", {
        "sessionId": session_id,
        "courseId": course_id,
        "nodeId": node_id,
    })
    return resp.get("tasks", [])


def get_node_tree(session_id: str, course_id: int, node_id: int) -> list:
    """Вложенное дерево папок и задач внутри папки."""
    resp = api_call("get-node-tree", {
        "sessionId": session_id,
        "courseId": course_id,
        "nodeId": node_id,
    })
    return resp.get("tree", [])


def flatten_tree(nodes: list, path: str = "") -> list:
    """Разворачивает дерево в плоский список [{'path', 'nodeId', 'name'}, ...]"""
    result = []
    for node in nodes:
        current = f"{path}/{node['name']}" if path else node["name"]
        if node.get("isFolder"):
            result.append({"path": current, "nodeId": node["nodeId"], "folder": True})
            result.extend(flatten_tree(node.get("children", []), current))
        else:
            result.append({"path": current, "nodeId": node["nodeId"], "folder": False})
    return result


def print_tree(nodes: list, indent: str = "") -> None:
    """Печатает дерево с отступами."""
    for node in nodes:
        icon = "[папка] " if node.get("isFolder") else "  [задача] "
        print(f"{indent}{icon}{node['name']}  (nodeId={node['nodeId']})")
        if node.get("isFolder"):
            print_tree(node.get("children", []), indent + "    ")


def main() -> None:
    parser = argparse.ArgumentParser(description="Вытащить задачи с dl.gsu.by")
    parser.add_argument("--course-id", type=int, required=True, help="ID курса")
    parser.add_argument("--session-id", required=True,
                        help="Session ID (DLSID, url-decoded) из cookies dl.gsu.by")
    parser.add_argument("--node-id", type=int,
                        help="ID конкретной папки (без него берётся весь курс)")
    parser.add_argument("--theory", action="store_true",
                        help="использовать корень теории вместо корня задач")
    parser.add_argument("--flat", action="store_true",
                        help="только задания внутри указанной папки, без подпапок")
    parser.add_argument("-o", "--output",
                        help="сохранить результат в JSON-файл")
    args = parser.parse_args()

    # Если папка не указана — берём корень задач (или теории) всего курса.
    node_id = args.node_id
    if node_id is None:
        print(f"Определяю корневые ноды курса {args.course_id}...")
        roots = get_course_node(args.session_id, args.course_id)
        node_id = roots["theoryRootId"] if args.theory else roots["tasksRootId"]
        print(f"Использую root nodeId = {node_id}")

    if args.flat:
        tasks = get_node_task_list(args.session_id, args.course_id, node_id)
        print(f"\nЗадачи в папке {node_id} ({len(tasks)} шт.):")
        for t in tasks:
            print(f"  {t['nodeId']}: {t['name']}")
        result = tasks
    else:
        tree = get_node_tree(args.session_id, args.course_id, node_id)
        print(f"\nДерево внутри папки {node_id}:\n")
        print_tree(tree)
        result = flatten_tree(tree)
        tasks_only = [r for r in result if not r["folder"]]
        print(f"\nВсего: {sum(1 for r in result if r['folder'])} папок, "
              f"{len(tasks_only)} задач")

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"\nСохранено в {args.output}")


if __name__ == "__main__":
    main()
