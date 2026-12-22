use graph_lab_rust::algorithms::*;
use graph_lab_rust::graph::{Graph, Vertex};
use std::collections::BTreeSet;

fn lab1236() -> Graph {
    Graph::from_text(include_str!("../examples/labs_1_3_6.graph")).unwrap()
}
fn lab4() -> Graph {
    Graph::from_text(include_str!("../examples/lab4.graph")).unwrap()
}
fn lab5a() -> Graph {
    Graph::from_text(include_str!("../examples/lab5_a.graph")).unwrap()
}
fn lab5b() -> Graph {
    Graph::from_text(include_str!("../examples/lab5_b.graph")).unwrap()
}
fn cycle4() -> Graph {
    Graph::from_text(include_str!("../examples/cycle4.graph")).unwrap()
}

#[test]
fn graph_crud_and_symmetry() {
    let mut g = Graph::new();
    for v in [0, 6, 20] {
        g.add_vertex(v).unwrap();
    }
    assert!(g.add_vertex(6).is_err());
    assert!(g.add_edge(0, 0, 1).is_err());
    assert!(g.add_edge(0, 100, 1).is_err());
    g.add_edge(0, 6, 5).unwrap();
    assert_eq!(g.weight(6, 0), Some(5));
    assert!(g.add_edge(6, 0, 8).is_err());
    g.set_weight(6, 0, 0).unwrap();
    assert_eq!(g.weight(0, 6), Some(0));
    g.add_edge(20, 6, 1).unwrap();
    assert_eq!(g.edge_count(), 2);
    let (ids, m) = g.adjacency_matrix();
    assert_eq!(ids, vec![0, 6, 20]);
    assert_eq!(m[0][1], Some(0));
    assert_eq!(m[0][2], None);
    g.remove_edge(6, 20).unwrap();
    assert!(!g.has_edge(20, 6));
    g.remove_vertex(6).unwrap();
    assert_eq!(g.edge_count(), 0);
    assert_eq!(g.degree(0).unwrap(), 0);
    assert_eq!(g.vertex_count(), 2);
}

#[test]
fn text_round_trip_and_invalid_cases() {
    let g = Graph::from_text("e 10 2 0 # zero weight\nv 10\nv 2\nv 99\n").unwrap();
    assert_eq!(g.weight(2, 10), Some(0));
    assert_eq!(g.degree(99).unwrap(), 0);
    assert_eq!(Graph::from_text(&g.to_text()).unwrap(), g);
    for bad in [
        "e 1 2",
        "v 1\nv 1",
        "v 1\ne 1 1",
        "v 1\nv 2\ne 1 2 -1",
        "v 1\nv 2\ne 1 2\ne 2 1",
        "bad",
    ] {
        assert!(Graph::from_text(bad).is_err(), "accepted: {bad}");
    }
}

#[test]
fn file_save_and_load() {
    let path = std::env::temp_dir().join(format!("graph_lab_test_{}.graph", std::process::id()));
    let g = lab4();
    g.save(&path).unwrap();
    let loaded = Graph::load(&path).unwrap();
    std::fs::remove_file(&path).unwrap();
    assert_eq!(loaded, g);
}

#[test]
fn lab1_and_2_traversals() {
    let g = lab1236();
    assert_eq!((g.vertex_count(), g.edge_count()), (6, 7));
    let deg: Vec<_> = g.vertices().map(|v| g.degree(v).unwrap()).collect();
    assert_eq!(deg, vec![3, 3, 2, 3, 1, 2]);
    assert_eq!(dfs(&g, 1).unwrap(), vec![1, 4, 2, 3, 6, 5]);
    assert_eq!(bfs(&g, 1).unwrap(), vec![1, 4, 5, 6, 2, 3]);
    assert!(dfs(&g, 100).is_err());
    assert!(bfs(&g, 100).is_err());
}

#[test]
fn lab3_metric_values() {
    let result = metrics(&lab1236(), MetricMode::Unweighted).unwrap();
    assert_eq!(
        result.eccentricities.values().copied().collect::<Vec<_>>(),
        vec![Some(2), Some(3), Some(3), Some(2), Some(3), Some(2)]
    );
    assert_eq!(result.radius, Some(2));
    assert_eq!(result.diameter, Some(3));
    assert_eq!(result.center, vec![1, 4, 6]);
    assert_eq!(result.periphery, vec![2, 3, 5]);
}

#[test]
fn lab4_shortest_paths_and_order() {
    let g = lab4();
    let d = dijkstra(&g, 2).unwrap();
    assert_eq!(
        d.distances.values().copied().collect::<Vec<_>>(),
        vec![Some(18), Some(0), Some(20), Some(9), Some(5), Some(11)]
    );
    assert_eq!(d.settled_order, vec![2, 5, 4, 6, 1, 3]);
    assert_eq!(d.path_to(3), Some(vec![2, 1, 3]));
    assert_eq!(d.path_to(2), Some(vec![2]));
    assert_eq!(d.path_to(7), None);
    for v in g.vertices() {
        let path = d.path_to(v).unwrap();
        let cost: u128 = path
            .windows(2)
            .map(|e| u128::from(g.weight(e[0], e[1]).unwrap()))
            .sum();
        assert_eq!(Some(cost), d.distances[&v]);
    }
}

#[test]
fn zero_weights_large_distances_and_weighted_metrics() {
    let mut g = Graph::with_vertices(4);
    g.add_edge(1, 2, 0).unwrap();
    g.add_edge(2, 3, u64::MAX).unwrap();
    g.add_edge(3, 4, u64::MAX).unwrap();
    let d = dijkstra(&g, 1).unwrap();
    assert_eq!(d.distances[&2], Some(0));
    assert_eq!(d.distances[&4], Some(2 * u128::from(u64::MAX)));
    assert_eq!(d.path_to(4), Some(vec![1, 2, 3, 4]));
    let weighted = metrics(&g, MetricMode::Weighted).unwrap();
    assert_eq!(weighted.diameter, Some(2 * u128::from(u64::MAX)));
    assert_eq!(weighted.radius, Some(u128::from(u64::MAX)));
    assert_eq!(weighted.center, vec![3]);
    let unweighted = metrics(&g, MetricMode::Unweighted).unwrap();
    assert_eq!(unweighted.radius, Some(2));
    assert_eq!(unweighted.diameter, Some(3));
}

#[test]
fn disconnected_and_empty_semantics() {
    let mut g = Graph::with_vertices(3);
    g.add_edge(1, 2, 4).unwrap();
    assert_eq!(bfs(&g, 1).unwrap(), vec![1, 2]);
    assert_eq!(dfs(&g, 1).unwrap(), vec![1, 2]);
    let d = dijkstra(&g, 1).unwrap();
    assert_eq!(d.distances[&3], None);
    assert_eq!(d.path_to(3), None);
    let m = metrics(&g, MetricMode::Unweighted).unwrap();
    assert!(m.eccentricities.values().all(Option::is_none));
    assert_eq!(m.radius, None);
    assert_eq!(m.diameter, None);
    assert!(m.center.is_empty());
    assert!(metrics(&Graph::new(), MetricMode::Unweighted).is_err());
    let m = metrics(&Graph::with_vertices(1), MetricMode::Unweighted).unwrap();
    assert_eq!(m.radius, Some(0));
    assert_eq!(m.diameter, Some(0));
    assert_eq!(m.center, vec![1]);
}

fn verify_euler(g: &Graph, path: &[Vertex]) {
    assert_eq!(path.first(), path.last());
    assert_eq!(path.len(), g.edge_count() + 1);
    let edges: BTreeSet<_> = path
        .windows(2)
        .map(|e| (e[0].min(e[1]), e[0].max(e[1])))
        .collect();
    let expected: BTreeSet<_> = g.edges().into_iter().map(|(u, v, _)| (u, v)).collect();
    assert_eq!(edges, expected);
}

#[test]
fn lab5_eulerian_cycles() {
    let a = lab5a();
    assert_eq!(a.edge_count(), 13);
    let snapshot = a.clone();
    verify_euler(&a, &eulerian_cycle(&a).unwrap());
    assert_eq!(a, snapshot);
    let b = lab5b();
    assert_eq!(b.edge_count(), 15);
    assert!(eulerian_cycle(&b).unwrap_err().contains("[2, 8]"));
}

#[test]
fn euler_connectivity_and_isolated_vertex() {
    let mut g = Graph::with_vertices(7);
    for (u, v) in [(1, 2), (2, 3), (3, 1), (4, 5), (5, 6), (6, 4)] {
        g.add_edge(u, v, 1).unwrap();
    }
    assert!(eulerian_cycle(&g).is_err());
    let mut g = cycle4();
    g.add_vertex(99).unwrap();
    verify_euler(&g, &eulerian_cycle(&g).unwrap());
    assert!(eulerian_cycle(&Graph::with_vertices(3)).is_err());
}

fn verify_hamilton(g: &Graph, path: &[Vertex]) {
    assert_eq!(path.first(), path.last());
    assert_eq!(path.len(), g.vertex_count() + 1);
    assert_eq!(
        path[..path.len() - 1]
            .iter()
            .copied()
            .collect::<BTreeSet<_>>(),
        g.vertices().collect()
    );
    assert!(path.windows(2).all(|e| g.has_edge(e[0], e[1])));
}

#[test]
fn hamilton_positive_and_negative() {
    let g = cycle4();
    verify_hamilton(&g, &hamiltonian_cycle(&g).unwrap());
    assert!(hamiltonian_cycle(&lab1236()).is_none()); // Вершина 5 степени 1.
    assert!(hamiltonian_cycle(&lab5a()).is_none());
    let g = lab5b();
    verify_hamilton(&g, &hamiltonian_cycle(&g).unwrap());
    assert!(hamiltonian_cycle(&Graph::with_vertices(2)).is_none());
}

#[test]
fn exhaustive_hamilton_on_all_five_vertex_graphs() {
    // Независимая проверка: перебираем все перестановки вершин 2–5,
    // сравниваем с результатом реализации с отсечениями.
    fn brute(g: &Graph, perm: &mut [u32], i: usize) -> bool {
        if i == perm.len() {
            return g.has_edge(1, perm[0])
                && perm.windows(2).all(|e| g.has_edge(e[0], e[1]))
                && g.has_edge(*perm.last().unwrap(), 1);
        }
        for j in i..perm.len() {
            perm.swap(i, j);
            let found = brute(g, perm, i + 1);
            perm.swap(i, j);
            if found {
                return true;
            }
        }
        false
    }
    let edges: Vec<_> = (1..=5)
        .flat_map(|u| (u + 1..=5).map(move |v| (u, v)))
        .collect();
    for mask in 0..(1_u32 << edges.len()) {
        let mut g = Graph::with_vertices(5);
        for (i, &(u, v)) in edges.iter().enumerate() {
            if mask & (1 << i) != 0 {
                g.add_edge(u, v, 1).unwrap();
            }
        }
        let expected = brute(&g, &mut [2, 3, 4, 5], 0);
        let result = hamiltonian_cycle(&g);
        assert_eq!(result.is_some(), expected, "mask={mask}");
        if let Some(path) = result {
            verify_hamilton(&g, &path);
        }
    }
}

#[test]
fn lab6_all_coloring_strategies() {
    let g = lab1236();
    let ldf = color_graph(&g, ColoringStrategy::LargestDegreeFirst);
    assert_eq!(ldf.order, vec![1, 2, 4, 3, 6, 5]);
    assert_eq!(
        ldf.classes().values().cloned().collect::<Vec<_>>(),
        vec![vec![1, 2], vec![4, 5, 6], vec![3]]
    );
    for s in [
        ColoringStrategy::FirstFit,
        ColoringStrategy::LargestDegreeFirst,
        ColoringStrategy::SaturationDegreeOrdering,
        ColoringStrategy::IncidenceDegreeOrdering,
        ColoringStrategy::SmallestDegreeLast,
    ] {
        let c = color_graph(&g, s);
        assert!(is_valid_coloring(&g, &c));
        assert_eq!(c.color_count(), 3);
    }
    assert_eq!(
        color_graph(&Graph::new(), ColoringStrategy::FirstFit).color_count(),
        0
    );
}

#[test]
fn dijkstra_matches_floyd_warshall() {
    // Независимая проверка всех пар на взвешенном графе из ЛР №4.
    let g = lab4();
    let n = g.vertex_count();
    let mut d = vec![vec![None::<u128>; n]; n];
    for (i, row) in d.iter_mut().enumerate() {
        row[i] = Some(0);
    }
    for (u, v, w) in g.edges() {
        d[(u - 1) as usize][(v - 1) as usize] = Some(w as u128);
        d[(v - 1) as usize][(u - 1) as usize] = Some(w as u128);
    }
    for k in 0..n {
        for i in 0..n {
            for j in 0..n {
                if let (Some(a), Some(b)) = (d[i][k], d[k][j]) {
                    let new = a + b;
                    if d[i][j].is_none_or(|old| new < old) {
                        d[i][j] = Some(new);
                    }
                }
            }
        }
    }
    for u in g.vertices() {
        let actual = dijkstra(&g, u).unwrap();
        assert_eq!(
            actual.distances.values().copied().collect::<Vec<_>>(),
            d[(u - 1) as usize]
        );
    }
}

#[test]
fn cli_smoke_test() {
    use std::io::Write;
    use std::process::{Command, Stdio};
    let mut child = Command::new(env!("CARGO_BIN_EXE_graph_lab_rust"))
        .arg("examples/labs_1_3_6.graph")
        .current_dir(env!("CARGO_MANIFEST_DIR"))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    child
        .stdin
        .as_mut()
        .unwrap()
        .write_all(b"8\n9\n1\n10\n1\n12\n1\n13\n14\n15\n2\n0\n")
        .unwrap();
    let output = child.wait_with_output().unwrap();
    assert!(output.status.success());
    let stdout = String::from_utf8(output.stdout).unwrap();
    for expected in [
        "DFS: 1 → 4 → 2 → 3 → 6 → 5",
        "BFS: 1 → 4 → 5 → 6 → 2 → 3",
        "Радиус: 2",
        "Диаметр: 3",
        "Эйлеров цикл не существует",
        "Гамильтонов цикл не существует",
        "Использовано цветов: 3",
        "Корректность раскраски: да",
    ] {
        assert!(stdout.contains(expected), "missing {expected}");
    }
}

#[test]
fn cli_edit_weight_cycles_save_and_load() {
    use std::io::Write;
    use std::process::{Command, Stdio};
    let path = std::env::temp_dir().join(format!("graph_lab_cli_{}.graph", std::process::id()));
    let mut child = Command::new(env!("CARGO_BIN_EXE_graph_lab_rust"))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    let commands = format!(
        "1\n4\n4\n1\n2\n5\n4\n2\n3\n2\n4\n3\n4\n3\n4\n4\n1\n1\n6\n1\n2\n0\n11\n1\n13\n14\n17\n{}\n5\n1\n2\n3\n4\n16\n{}\nда\n7\n0\n",
        path.display(), path.display()
    );
    child
        .stdin
        .as_mut()
        .unwrap()
        .write_all(commands.as_bytes())
        .unwrap();
    let output = child.wait_with_output().unwrap();
    assert!(output.status.success());
    let text = String::from_utf8(output.stdout).unwrap();
    for expected in [
        "Создан граф из 4 вершин.",
        "Новый вес ребра 1–2: 0.",
        "Эйлеров цикл существует:",
        "Гамильтонов цикл существует:",
        "Граф сохранён.",
        "Граф загружен.",
        "1: [2: 0, 4: 1]",
    ] {
        assert!(text.contains(expected), "missing {expected}");
    }
    let graph = Graph::load(&path).unwrap();
    std::fs::remove_file(&path).unwrap();
    assert_eq!(graph.edge_count(), 4);
    assert_eq!(graph.weight(1, 2), Some(0));
}

#[test]
fn components_connected_and_empty() {
    assert_eq!(
        connected_components(&lab1236()),
        vec![vec![1, 2, 3, 4, 5, 6]]
    );
    assert!(connected_components(&Graph::new()).is_empty());
    assert_eq!(
        connected_components(&Graph::with_vertices(1)),
        vec![vec![1]]
    );
    assert_eq!(
        connected_components(&Graph::with_vertices(3)),
        vec![vec![1], vec![2], vec![3]]
    );
}

#[test]
fn components_disconnected_and_zero_weight() {
    let graph = Graph::from_text(
        "v 10\nv 20\nv 30\nv 99\nv 100\nv 101\ne 10 30 0\ne 20 30 5\ne 99 100 1\n",
    )
    .unwrap();
    assert_eq!(
        connected_components(&graph),
        vec![vec![10, 20, 30], vec![99, 100], vec![101]]
    );
}

#[test]
fn components_change_after_editing() {
    let mut graph = Graph::from_text(include_str!("../examples/components.graph")).unwrap();
    assert_eq!(connected_components(&graph).len(), 3);
    graph.add_edge(3, 4, 1).unwrap();
    assert_eq!(connected_components(&graph).len(), 2);
    graph.add_edge(5, 6, 1).unwrap();
    assert_eq!(connected_components(&graph).len(), 1);
    graph.remove_edge(3, 4).unwrap();
    assert_eq!(connected_components(&graph).len(), 2);
}

#[test]
fn cli_components_example() {
    use std::io::Write;
    use std::process::{Command, Stdio};
    let mut child = Command::new(env!("CARGO_BIN_EXE_graph_lab_rust"))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    child
        .stdin
        .as_mut()
        .unwrap()
        .write_all(b"18\n6\n19\n0\n")
        .unwrap();
    let output = child.wait_with_output().unwrap();
    assert!(output.status.success());
    let text = String::from_utf8(output.stdout).unwrap();
    for expected in [
        "Количество компонент связности: 3",
        "Компонента 1: [1, 2, 3]",
        "Компонента 2: [4, 5]",
        "Компонента 3: [6]",
        "Граф несвязный.",
    ] {
        assert!(text.contains(expected), "missing {expected}");
    }
}
