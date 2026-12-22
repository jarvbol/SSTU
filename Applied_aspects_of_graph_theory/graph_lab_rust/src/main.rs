use graph_lab_rust::algorithms::{
    bfs, color_graph, connected_components, dfs, dijkstra, eulerian_cycle, hamiltonian_cycle,
    is_valid_coloring, metrics, ColoringStrategy, MetricMode,
};
use graph_lab_rust::graph::{Distance, Graph, GraphResult, Vertex, Weight};
use std::io::{self, Write};
use std::path::Path;
use std::process::ExitCode;

const MENU: &str = r#"
══════════════════════════════════════════════════════════
     ПРИКЛАДНЫЕ АСПЕКТЫ ТЕОРИИ ГРАФОВ
══════════════════════════════════════════════════════════
  1. Создать новый граф
  2. Добавить вершину
  3. Удалить вершину
  4. Добавить ребро (с весом или без)
  5. Удалить ребро
  6. Изменить вес ребра
  7. Вывести списки смежности
  8. Вывести матрицу смежности
  9. Обход в глубину (DFS)
 10. Обход в ширину (BFS)
 11. Алгоритм Дейкстры
 12. Эксцентриситеты, радиус и диаметр
 13. Эйлеров цикл
 14. Гамильтонов цикл
 15. Раскраска графа
 16. Загрузить граф из файла
 17. Сохранить граф в файл
 18. Загрузить пример лабораторной работы
 19. Компоненты связности (индивидуальное задание)
  0. Выход
══════════════════════════════════════════════════════════"#;

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let mut graph = match args.as_slice() {
        [] => Graph::new(),
        [flag] if flag == "--help" || flag == "-h" => {
            println!("Использование: graph_lab_rust [путь_к_файлу.graph]\nБез аргументов создаётся пустой граф.");
            return ExitCode::SUCCESS;
        }
        [path] => match Graph::load(path) {
            Ok(g) => g,
            Err(error) => {
                eprintln!("Ошибка загрузки: {error}");
                return ExitCode::FAILURE;
            }
        },
        _ => {
            eprintln!("Ожидается не более одного аргумента: путь к файлу графа.");
            return ExitCode::FAILURE;
        }
    };

    println!("Большаков Валентин · Б1-ИФСТ-32 · СГТУ · 2026");
    loop {
        println!(
            "{MENU}\nГраф: {} вершин, {} рёбер",
            graph.vertex_count(),
            graph.edge_count()
        );
        let choice = match prompt("Выберите действие: ") {
            Ok(s) => s,
            Err(_) => {
                println!("Завершение.");
                return ExitCode::SUCCESS;
            }
        };
        if choice == "0" {
            println!("Работа завершена.");
            return ExitCode::SUCCESS;
        }
        if let Err(error) = execute(&choice, &mut graph) {
            println!("Ошибка: {error}");
        }
    }
}

fn prompt(label: &str) -> GraphResult<String> {
    print!("{label}");
    io::stdout().flush().map_err(|e| e.to_string())?;
    let mut line = String::new();
    if io::stdin()
        .read_line(&mut line)
        .map_err(|e| e.to_string())?
        == 0
    {
        return Err("Конец ввода.".into());
    }
    Ok(line.trim().to_owned())
}

fn number<T: std::str::FromStr>(label: &str) -> GraphResult<T> {
    prompt(label)?
        .parse::<T>()
        .map_err(|_| "Введите допустимое неотрицательное целое число.".into())
}

fn vertex(label: &str) -> GraphResult<Vertex> {
    number(label)
}

fn weight() -> GraphResult<Weight> {
    let text = prompt("Вес ребра (Enter = 1): ")?;
    if text.is_empty() {
        Ok(1)
    } else {
        text.parse::<Weight>()
            .map_err(|_| "Вес должен быть неотрицательным целым числом.".into())
    }
}

fn endpoints() -> GraphResult<(Vertex, Vertex)> {
    Ok((vertex("Первая вершина: ")?, vertex("Вторая вершина: ")?))
}

fn confirm_replace(graph: &Graph) -> GraphResult<bool> {
    if graph.vertex_count() == 0 {
        return Ok(true);
    }
    let answer = prompt("Текущий граф будет заменён. Продолжить? [д/н]: ")?;
    Ok(matches!(
        answer.to_lowercase().as_str(),
        "д" | "да" | "y" | "yes"
    ))
}

fn route(vertices: &[Vertex]) -> String {
    vertices
        .iter()
        .map(ToString::to_string)
        .collect::<Vec<_>>()
        .join(" → ")
}

fn distance(value: Option<Distance>) -> String {
    value.map_or_else(|| "∞".into(), |n| n.to_string())
}

fn execute(choice: &str, graph: &mut Graph) -> GraphResult<()> {
    match choice {
        "1" => {
            let n: u32 = number("Количество вершин (номера от 1 до N; 0 = пустой граф): ")?;
            if confirm_replace(graph)? {
                *graph = Graph::with_vertices(n);
                println!("Создан граф из {n} вершин.");
            }
        }
        "2" => {
            let v = vertex("Номер новой вершины: ")?;
            graph.add_vertex(v)?;
            println!("Вершина {v} добавлена.");
        }
        "3" => {
            let v = vertex("Номер удаляемой вершины: ")?;
            graph.remove_vertex(v)?;
            println!("Вершина {v} и её инцидентные рёбра удалены.");
        }
        "4" => {
            let (u, v) = endpoints()?;
            let w = weight()?;
            graph.add_edge(u, v, w)?;
            println!("Ребро {u}–{v}, вес {w}, добавлено.");
        }
        "5" => {
            let (u, v) = endpoints()?;
            graph.remove_edge(u, v)?;
            println!("Ребро {u}–{v} удалено.");
        }
        "6" => {
            let (u, v) = endpoints()?;
            let w = weight()?;
            graph.set_weight(u, v, w)?;
            println!("Новый вес ребра {u}–{v}: {w}.");
        }
        "7" => print_lists(graph),
        "8" => print_matrix(graph),
        "9" | "10" => {
            let s = vertex("Начальная вершина: ")?;
            let traversal = if choice == "9" {
                dfs(graph, s)?
            } else {
                bfs(graph, s)?
            };
            println!(
                "{}: {}",
                if choice == "9" { "DFS" } else { "BFS" },
                route(&traversal)
            );
            println!(
                "Посещено {}/{} вершин.",
                traversal.len(),
                graph.vertex_count()
            );
            let absent: Vec<_> = graph
                .vertices()
                .filter(|u| !traversal.contains(u))
                .collect();
            if !absent.is_empty() {
                println!("Недостижимые вершины: {absent:?}");
            }
        }
        "11" => {
            let s = vertex("Начальная вершина: ")?;
            let answer = dijkstra(graph, s)?;
            println!("Порядок фиксации: {}", route(&answer.settled_order));
            println!("{:<12} {:<24} Кратчайший путь", "Вершина", "Расстояние");
            for (&v, &d) in &answer.distances {
                let path = answer
                    .path_to(v)
                    .map_or_else(|| "нет пути".into(), |p| route(&p));
                println!("{v:<12} {:<24} {path}", distance(d));
            }
        }
        "12" => {
            println!("1. Невзвешенные расстояния (число рёбер, как в ЛР №3)\n2. Взвешенные расстояния (сумма весов)");
            let mode = match prompt("Выберите режим (Enter = 1): ")?.as_str() {
                "" | "1" => MetricMode::Unweighted,
                "2" => MetricMode::Weighted,
                _ => return Err("Неизвестный режим.".into()),
            };
            let result = metrics(graph, mode)?;
            for (&v, &e) in &result.eccentricities {
                println!("ε({v}) = {}", distance(e));
            }
            println!(
                "Радиус: {}\nДиаметр: {}",
                distance(result.radius),
                distance(result.diameter)
            );
            if result.radius.is_none() {
                println!(
                    "Граф несвязный. Конечные радиус, диаметр, центр и окраина не определены."
                );
            } else {
                println!(
                    "Центр: {:?}\nОкраина: {:?}",
                    result.center, result.periphery
                );
            }
        }
        "13" => {
            let odd: Vec<_> = graph
                .vertices()
                .filter(|&v| !graph.degree(v).unwrap().is_multiple_of(2))
                .collect();
            println!("Вершины нечётной степени: {odd:?}");
            match eulerian_cycle(graph) {
                Ok(path) => {
                    println!("Эйлеров цикл существует: {}", route(&path));
                    println!(
                        "Использовано {} из {} рёбер.",
                        path.len() - 1,
                        graph.edge_count()
                    );
                }
                Err(reason) => println!("Эйлеров цикл не существует. {reason}"),
            }
        }
        "14" => {
            if graph.vertex_count() > 20 {
                println!("Внимание: точный поиск гамильтонова цикла на больших графах может занять значительное время.");
                let answer = prompt("Продолжить поиск? [д/н]: ")?;
                if !matches!(answer.to_lowercase().as_str(), "д" | "да" | "y" | "yes") {
                    println!("Поиск отменён.");
                    return Ok(());
                }
            }
            match hamiltonian_cycle(graph) {
                Some(path) => println!("Гамильтонов цикл существует: {}", route(&path)),
                None => println!("Гамильтонов цикл не существует."),
            }
        }
        "15" => {
            println!("1. First Fit\n2. Largest-Degree-First (LDF)\n3. Saturation-Degree-Ordering (SatDO)\n4. Incidence-Degree-Ordering (IDO)\n5. Smallest-Degree-Last (SDL)");
            let selected = prompt("Выберите метод (Enter = 2): ")?;
            let strategy = match selected.as_str() {
                "1" => ColoringStrategy::FirstFit,
                "" | "2" => ColoringStrategy::LargestDegreeFirst,
                "3" => ColoringStrategy::SaturationDegreeOrdering,
                "4" => ColoringStrategy::IncidenceDegreeOrdering,
                "5" => ColoringStrategy::SmallestDegreeLast,
                _ => return Err("Неизвестный метод раскраски.".into()),
            };
            let result = color_graph(graph, strategy);
            println!("Порядок: {}", route(&result.order));
            for (c, vs) in result.classes() {
                println!("Цвет {c}: {vs:?}");
            }
            println!("Использовано цветов: {}", result.color_count());
            println!(
                "Корректность раскраски: {}",
                if is_valid_coloring(graph, &result) {
                    "да"
                } else {
                    "нет"
                }
            );
            println!(
                "Жадная раскраска не гарантирует минимального числа цветов на произвольном графе."
            );
        }
        "16" => {
            let path = prompt("Путь к файлу графа: ")?;
            let replacement = Graph::load(&path)?;
            if confirm_replace(graph)? {
                *graph = replacement;
                println!("Граф загружен.");
            }
        }
        "17" => {
            let path = prompt("Путь для сохранения: ")?;
            if Path::new(&path).exists() {
                let a = prompt("Файл существует. Перезаписать? [д/н]: ")?;
                if !matches!(a.to_lowercase().as_str(), "д" | "да" | "y" | "yes") {
                    println!("Сохранение отменено.");
                    return Ok(());
                }
            }
            graph.save(&path)?;
            println!("Граф сохранён.");
        }
        "18" => {
            println!("1. Лабораторные №1–3, №6\n2. Лабораторная №4 — взвешенный граф 2\n3. Лабораторная №5 — граф А\n4. Лабораторная №5 — граф Б\n5. Цикл из четырёх вершин (демо)\n6. Несвязный граф (индивидуальное задание)");
            let text = match prompt("Выберите пример: ")?.as_str() {
                "1" => include_str!("../examples/labs_1_3_6.graph"),
                "2" => include_str!("../examples/lab4.graph"),
                "3" => include_str!("../examples/lab5_a.graph"),
                "4" => include_str!("../examples/lab5_b.graph"),
                "5" => include_str!("../examples/cycle4.graph"),
                "6" => include_str!("../examples/components.graph"),
                _ => return Err("Неизвестный пример.".into()),
            };
            let replacement = Graph::from_text(text)?;
            if confirm_replace(graph)? {
                *graph = replacement;
                println!("Пример загружен.");
            }
        }
        "19" => {
            let components = connected_components(graph);
            println!("Количество компонент связности: {}", components.len());
            for (i, component) in components.iter().enumerate() {
                println!("Компонента {}: {:?}", i + 1, component);
            }
            match components.len() {
                0 => println!("Граф пуст."),
                1 => println!("Граф связный."),
                _ => println!("Граф несвязный."),
            }
        }
        _ => return Err("Неизвестный пункт меню.".into()),
    }
    Ok(())
}

fn print_lists(graph: &Graph) {
    if graph.vertex_count() == 0 {
        println!("Граф пуст.");
        return;
    }
    println!("Списки смежности (сосед: вес):");
    for v in graph.vertices() {
        let neighbors = graph
            .neighbors(v)
            .unwrap()
            .iter()
            .map(|(u, w)| format!("{u}: {w}"))
            .collect::<Vec<_>>()
            .join(", ");
        println!(
            "{v}: [{}]   степень = {}",
            neighbors,
            graph.degree(v).unwrap()
        );
    }
}

fn print_matrix(graph: &Graph) {
    let (vertices, matrix) = graph.adjacency_matrix();
    if vertices.is_empty() {
        println!("Граф пуст.");
        return;
    }
    let width = matrix
        .iter()
        .flatten()
        .filter_map(|&w| w)
        .map(|w| w.to_string().len())
        .chain(vertices.iter().map(|v| v.to_string().len()))
        .max()
        .unwrap_or(1)
        + 2;
    print!("{:>width$}", "", width = width);
    for v in &vertices {
        print!("{v:>width$}", width = width);
    }
    println!();
    for (i, v) in vertices.iter().enumerate() {
        print!("{v:>width$}", width = width);
        for w in &matrix[i] {
            let text = w.map_or_else(|| "—".into(), |w| w.to_string());
            print!("{text:>width$}", width = width);
        }
        println!();
    }
    println!("— означает отсутствие ребра (в том числе на диагонали). 0 — допустимый вес существующего ребра.");
}
