use crate::graph::{Distance, Graph, GraphResult, Vertex};
use std::cmp::Reverse;
use std::collections::{BTreeMap, BTreeSet, BinaryHeap, VecDeque};

fn require_vertex(graph: &Graph, start: Vertex) -> GraphResult<()> {
    if graph.contains_vertex(start) {
        Ok(())
    } else {
        Err(format!("Вершина {start} отсутствует."))
    }
}

/// DFS: стек; соседей помещаем в стек в обратном порядке, чтобы первой
/// обрабатывалась вершина с наименьшим номером.
pub fn dfs(graph: &Graph, start: Vertex) -> GraphResult<Vec<Vertex>> {
    require_vertex(graph, start)?;
    let mut seen = BTreeSet::new();
    let mut order = Vec::new();
    let mut stack = vec![start];
    while let Some(u) = stack.pop() {
        if !seen.insert(u) {
            continue;
        }
        order.push(u);
        for &v in graph.neighbors(u).unwrap().keys().rev() {
            if !seen.contains(&v) {
                stack.push(v);
            }
        }
    }
    Ok(order)
}

/// BFS: очередь FIFO. Вершины отмечаются в момент добавления в очередь.
pub fn bfs(graph: &Graph, start: Vertex) -> GraphResult<Vec<Vertex>> {
    require_vertex(graph, start)?;
    let mut seen = BTreeSet::from([start]);
    let mut order = Vec::new();
    let mut queue = VecDeque::from([start]);
    while let Some(u) = queue.pop_front() {
        order.push(u);
        for &v in graph.neighbors(u).unwrap().keys() {
            if seen.insert(v) {
                queue.push_back(v);
            }
        }
    }
    Ok(order)
}

/// Компоненты связности неориентированного графа.
/// Каждый новый BFS начинается с ещё не посещённой вершины и полностью
/// обходит её компоненту. Изолированная вершина образует отдельную компоненту.
/// Пустой граф возвращает пустой список. Веса рёбер не учитываются.
pub fn connected_components(graph: &Graph) -> Vec<Vec<Vertex>> {
    let mut seen = BTreeSet::new();
    let mut components = Vec::new();

    for start in graph.vertices() {
        if !seen.insert(start) {
            continue;
        }
        let mut queue = VecDeque::from([start]);
        let mut component = Vec::new();

        while let Some(u) = queue.pop_front() {
            component.push(u);
            for &v in graph.neighbors(u).unwrap().keys() {
                if seen.insert(v) {
                    queue.push_back(v);
                }
            }
        }

        component.sort_unstable();
        components.push(component);
    }

    components
}

/// Кратчайшие расстояния по числу рёбер (BFS).
pub fn bfs_distances(
    graph: &Graph,
    start: Vertex,
) -> GraphResult<BTreeMap<Vertex, Option<Distance>>> {
    require_vertex(graph, start)?;
    let mut distances: BTreeMap<_, _> = graph.vertices().map(|v| (v, None)).collect();
    distances.insert(start, Some(0));
    let mut queue = VecDeque::from([start]);
    while let Some(u) = queue.pop_front() {
        let d = distances[&u].unwrap();
        for &v in graph.neighbors(u).unwrap().keys() {
            if distances[&v].is_none() {
                distances.insert(v, Some(d + 1));
                queue.push_back(v);
            }
        }
    }
    Ok(distances)
}

#[derive(Debug, Clone)]
pub struct DijkstraResult {
    pub start: Vertex,
    /// None — вершина недостижима.
    pub distances: BTreeMap<Vertex, Option<Distance>>,
    pub predecessors: BTreeMap<Vertex, Vertex>,
    pub settled_order: Vec<Vertex>,
}

impl DijkstraResult {
    /// Восстановление пути по предшественникам.
    pub fn path_to(&self, target: Vertex) -> Option<Vec<Vertex>> {
        self.distances.get(&target).copied().flatten()?;
        let mut result = vec![target];
        let mut current = target;
        while current != self.start {
            current = *self.predecessors.get(&current)?;
            result.push(current);
        }
        result.reverse();
        Some(result)
    }
}

/// Дейкстра с минимальной кучей (через Reverse) и релаксацией рёбер.
/// u128 для сумм предотвращает переполнение даже при больших весах u64.
pub fn dijkstra(graph: &Graph, start: Vertex) -> GraphResult<DijkstraResult> {
    require_vertex(graph, start)?;
    let mut distances: BTreeMap<_, Option<Distance>> =
        graph.vertices().map(|v| (v, None)).collect();
    let mut predecessors = BTreeMap::new();
    let mut settled_order = Vec::new();
    let mut queue = BinaryHeap::new();
    distances.insert(start, Some(0));
    queue.push(Reverse((0_u128, start)));

    while let Some(Reverse((du, u))) = queue.pop() {
        if distances[&u] != Some(du) {
            continue; // Устаревшая метка.
        }
        settled_order.push(u);
        for (&v, &weight) in graph.neighbors(u).unwrap() {
            let alternative = du + Distance::from(weight);
            if distances[&v].is_none_or(|old| alternative < old) {
                distances.insert(v, Some(alternative));
                predecessors.insert(v, u);
                queue.push(Reverse((alternative, v)));
            }
        }
    }
    Ok(DijkstraResult {
        start,
        distances,
        predecessors,
        settled_order,
    })
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MetricMode {
    Unweighted,
    Weighted,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Metrics {
    pub eccentricities: BTreeMap<Vertex, Option<Distance>>,
    pub radius: Option<Distance>,
    pub diameter: Option<Distance>,
    pub center: Vec<Vertex>,
    pub periphery: Vec<Vertex>,
}

/// Эксцентриситеты — максимумы кратчайших расстояний из каждой вершины.
/// В несвязном графе расстояния до недостижимых вершин считаются бесконечными;
/// конечные радиус, диаметр, центр и периферия в этом случае не определены.
pub fn metrics(graph: &Graph, mode: MetricMode) -> GraphResult<Metrics> {
    if graph.vertex_count() == 0 {
        return Err("Пустой граф: метрические характеристики не определены.".into());
    }
    let mut eccentricities = BTreeMap::new();
    for u in graph.vertices() {
        let distances = match mode {
            MetricMode::Unweighted => bfs_distances(graph, u)?,
            MetricMode::Weighted => dijkstra(graph, u)?.distances,
        };
        let e = if distances.values().any(Option::is_none) {
            None
        } else {
            distances.values().filter_map(|&x| x).max()
        };
        eccentricities.insert(u, e);
    }
    if eccentricities.values().any(Option::is_none) {
        return Ok(Metrics {
            eccentricities,
            radius: None,
            diameter: None,
            center: Vec::new(),
            periphery: Vec::new(),
        });
    }
    let radius = eccentricities.values().filter_map(|&e| e).min();
    let diameter = eccentricities.values().filter_map(|&e| e).max();
    let center = eccentricities
        .iter()
        .filter_map(|(&v, &e)| (e == radius).then_some(v))
        .collect();
    let periphery = eccentricities
        .iter()
        .filter_map(|(&v, &e)| (e == diameter).then_some(v))
        .collect();
    Ok(Metrics {
        eccentricities,
        radius,
        diameter,
        center,
        periphery,
    })
}

/// Алгоритм Хиерхольцера. Изолированные вершины не мешают обходу рёбер.
/// В данной программе цикл должен содержать хотя бы одно ребро.
pub fn eulerian_cycle(graph: &Graph) -> GraphResult<Vec<Vertex>> {
    if graph.edge_count() == 0 {
        return Err("Граф не содержит рёбер (нет нетривиального эйлерова цикла).".into());
    }
    let odd: Vec<_> = graph
        .vertices()
        .filter(|&u| !graph.degree(u).unwrap().is_multiple_of(2))
        .collect();
    if !odd.is_empty() {
        return Err(format!("Нечётные степени у вершин: {odd:?}."));
    }
    let start = graph
        .vertices()
        .find(|&u| graph.degree(u).unwrap() > 0)
        .unwrap();
    let reached: BTreeSet<_> = bfs(graph, start)?.into_iter().collect();
    if graph
        .vertices()
        .any(|u| graph.degree(u).unwrap() > 0 && !reached.contains(&u))
    {
        return Err("Рёбра находятся в нескольких компонентах связности.".into());
    }
    // Локальная копия: исходный граф не изменяется.
    let mut adj: BTreeMap<Vertex, BTreeSet<Vertex>> = graph
        .vertices()
        .map(|u| (u, graph.neighbors(u).unwrap().keys().copied().collect()))
        .collect();
    let mut stack = vec![start];
    let mut circuit = Vec::with_capacity(graph.edge_count() + 1);
    while let Some(&u) = stack.last() {
        let next = adj[&u].iter().next().copied();
        if let Some(v) = next {
            adj.get_mut(&u).unwrap().remove(&v);
            adj.get_mut(&v).unwrap().remove(&u);
            stack.push(v);
        } else {
            circuit.push(stack.pop().unwrap());
        }
    }
    circuit.reverse();
    if circuit.len() != graph.edge_count() + 1 || circuit.first() != circuit.last() {
        return Err("Не удалось построить замкнутый обход всех рёбер.".into());
    }
    Ok(circuit)
}

/// Точный поиск гамильтонова цикла с возвратом (backtracking).
/// Сложность в худшем случае экспоненциальная. Для простого графа цикл
/// должен иметь не менее трёх вершин; начальная вершина повторяется в конце.
pub fn hamiltonian_cycle(graph: &Graph) -> Option<Vec<Vertex>> {
    let n = graph.vertex_count();
    if n < 3 || graph.vertices().any(|v| graph.degree(v).unwrap() < 2) {
        return None;
    }
    let start = graph.vertices().next()?;
    if bfs(graph, start).ok()?.len() != n {
        return None;
    }
    let mut path = vec![start];
    let mut used = BTreeSet::from([start]);
    if hamilton_search(graph, start, &mut path, &mut used) {
        path.push(start);
        Some(path)
    } else {
        None
    }
}

fn hamilton_search(
    graph: &Graph,
    start: Vertex,
    path: &mut Vec<Vertex>,
    used: &mut BTreeSet<Vertex>,
) -> bool {
    let last = *path.last().unwrap();
    if path.len() == graph.vertex_count() {
        return graph.has_edge(last, start);
    }

    // Любой ещё не посещённый узел должен иметь в остатке минимум двух
    // потенциальных соседей (непосещённые + концы строящегося пути).
    for v in graph.vertices().filter(|v| !used.contains(v)) {
        let available = graph
            .neighbors(v)
            .unwrap()
            .keys()
            .filter(|&&u| !used.contains(&u) || u == last || u == start)
            .count();
        if available < 2 {
            return false;
        }
    }

    for &v in graph.neighbors(last).unwrap().keys() {
        if used.insert(v) {
            path.push(v);
            if hamilton_search(graph, start, path, used) {
                return true;
            }
            path.pop();
            used.remove(&v);
        }
    }
    false
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ColoringStrategy {
    FirstFit,
    LargestDegreeFirst,
    SaturationDegreeOrdering,
    IncidenceDegreeOrdering,
    SmallestDegreeLast,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Coloring {
    pub colors: BTreeMap<Vertex, usize>,
    pub order: Vec<Vertex>,
}

impl Coloring {
    pub fn color_count(&self) -> usize {
        self.colors.values().copied().max().unwrap_or(0)
    }

    pub fn classes(&self) -> BTreeMap<usize, Vec<Vertex>> {
        let mut classes = BTreeMap::new();
        for (&v, &c) in &self.colors {
            classes.entry(c).or_insert_with(Vec::new).push(v);
        }
        classes
    }
}

/// Жадная последовательная раскраска. Реализованы все пять способов
/// определения приоритета из методических материалов к работе №6.
/// При равных приоритетах используется меньший номер вершины.
pub fn color_graph(graph: &Graph, strategy: ColoringStrategy) -> Coloring {
    let mut colors: BTreeMap<Vertex, usize> = BTreeMap::new();
    let mut order = Vec::new();
    let mut remaining: BTreeSet<_> = graph.vertices().collect();
    let mut fixed_order: Vec<_> = graph.vertices().collect();
    match strategy {
        ColoringStrategy::LargestDegreeFirst => {
            fixed_order.sort_by_key(|&v| (Reverse(graph.degree(v).unwrap()), v));
        }
        ColoringStrategy::SmallestDegreeLast => {
            let mut rest = remaining.clone();
            fixed_order.clear();
            while let Some(v) = rest.iter().copied().min_by_key(|&u| {
                let degree = graph
                    .neighbors(u)
                    .unwrap()
                    .keys()
                    .filter(|&&v| rest.contains(&v))
                    .count();
                (degree, u)
            }) {
                rest.remove(&v);
                fixed_order.push(v);
            }
            fixed_order.reverse();
        }
        _ => {}
    }

    while !remaining.is_empty() {
        let v = match strategy {
            ColoringStrategy::FirstFit
            | ColoringStrategy::LargestDegreeFirst
            | ColoringStrategy::SmallestDegreeLast => fixed_order[order.len()],
            ColoringStrategy::SaturationDegreeOrdering => *remaining
                .iter()
                .min_by_key(|&&v| {
                    let saturation = graph
                        .neighbors(v)
                        .unwrap()
                        .keys()
                        .filter_map(|u| colors.get(u).copied())
                        .collect::<BTreeSet<_>>()
                        .len();
                    (Reverse(saturation), Reverse(graph.degree(v).unwrap()), v)
                })
                .unwrap(),
            ColoringStrategy::IncidenceDegreeOrdering => *remaining
                .iter()
                .min_by_key(|&&v| {
                    let incidence = graph
                        .neighbors(v)
                        .unwrap()
                        .keys()
                        .filter(|&&u| colors.contains_key(&u))
                        .count();
                    (Reverse(incidence), Reverse(graph.degree(v).unwrap()), v)
                })
                .unwrap(),
        };
        let forbidden: BTreeSet<_> = graph
            .neighbors(v)
            .unwrap()
            .keys()
            .filter_map(|u| colors.get(u).copied())
            .collect();
        let c = (1..).find(|c| !forbidden.contains(c)).unwrap();
        colors.insert(v, c);
        remaining.remove(&v);
        order.push(v);
    }
    Coloring { colors, order }
}

pub fn is_valid_coloring(graph: &Graph, coloring: &Coloring) -> bool {
    coloring.colors.len() == graph.vertex_count()
        && graph
            .vertices()
            .all(|v| coloring.colors.get(&v).is_some_and(|&c| c > 0))
        && graph
            .edges()
            .iter()
            .all(|&(u, v, _)| coloring.colors[&u] != coloring.colors[&v])
}
