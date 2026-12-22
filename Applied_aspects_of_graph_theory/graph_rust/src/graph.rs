use std::collections::BTreeMap;
use std::fmt::Write as _;
use std::fs;
use std::path::Path;

pub type Vertex = u32;
pub type Weight = u64;
pub type Distance = u128;
pub type GraphResult<T> = Result<T, String>;

/// Простой неориентированный граф. Ребро хранится в обеих строках смежности.
/// Номера вершин произвольны; вес ребра — целое неотрицательное число.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Graph {
    adjacency: BTreeMap<Vertex, BTreeMap<Vertex, Weight>>,
}

impl Graph {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn with_vertices(n: u32) -> Self {
        Self {
            adjacency: (1..=n).map(|v| (v, BTreeMap::new())).collect(),
        }
    }

    pub fn vertex_count(&self) -> usize {
        self.adjacency.len()
    }

    pub fn edge_count(&self) -> usize {
        self.adjacency.values().map(BTreeMap::len).sum::<usize>() / 2
    }

    pub fn vertices(&self) -> impl Iterator<Item = Vertex> + '_ {
        self.adjacency.keys().copied()
    }

    pub fn contains_vertex(&self, v: Vertex) -> bool {
        self.adjacency.contains_key(&v)
    }

    pub fn neighbors(&self, v: Vertex) -> Option<&BTreeMap<Vertex, Weight>> {
        self.adjacency.get(&v)
    }

    pub fn degree(&self, v: Vertex) -> GraphResult<usize> {
        self.neighbors(v)
            .map(BTreeMap::len)
            .ok_or_else(|| format!("Вершина {v} отсутствует."))
    }

    pub fn weight(&self, u: Vertex, v: Vertex) -> Option<Weight> {
        self.neighbors(u)?.get(&v).copied()
    }

    pub fn has_edge(&self, u: Vertex, v: Vertex) -> bool {
        self.weight(u, v).is_some()
    }

    pub fn edges(&self) -> Vec<(Vertex, Vertex, Weight)> {
        let mut result = Vec::with_capacity(self.edge_count());
        for (&u, row) in &self.adjacency {
            for (&v, &w) in row {
                if u < v {
                    result.push((u, v, w));
                }
            }
        }
        result
    }

    pub fn add_vertex(&mut self, v: Vertex) -> GraphResult<()> {
        if self.contains_vertex(v) {
            return Err(format!("Вершина {v} уже существует."));
        }
        self.adjacency.insert(v, BTreeMap::new());
        Ok(())
    }

    pub fn remove_vertex(&mut self, v: Vertex) -> GraphResult<()> {
        let neighbors = self
            .adjacency
            .remove(&v)
            .ok_or_else(|| format!("Вершина {v} отсутствует."))?;
        for u in neighbors.keys() {
            if let Some(row) = self.adjacency.get_mut(u) {
                row.remove(&v);
            }
        }
        Ok(())
    }

    pub fn add_edge(&mut self, u: Vertex, v: Vertex, weight: Weight) -> GraphResult<()> {
        self.validate_endpoints(u, v)?;
        if self.has_edge(u, v) {
            return Err(format!(
                "Ребро {u}–{v} уже существует. Измените его вес отдельно."
            ));
        }
        self.adjacency.get_mut(&u).unwrap().insert(v, weight);
        self.adjacency.get_mut(&v).unwrap().insert(u, weight);
        Ok(())
    }

    pub fn remove_edge(&mut self, u: Vertex, v: Vertex) -> GraphResult<()> {
        self.validate_endpoints(u, v)?;
        if !self.has_edge(u, v) {
            return Err(format!("Ребро {u}–{v} отсутствует."));
        }
        self.adjacency.get_mut(&u).unwrap().remove(&v);
        self.adjacency.get_mut(&v).unwrap().remove(&u);
        Ok(())
    }

    pub fn set_weight(&mut self, u: Vertex, v: Vertex, weight: Weight) -> GraphResult<()> {
        self.validate_endpoints(u, v)?;
        if !self.has_edge(u, v) {
            return Err(format!("Ребро {u}–{v} отсутствует."));
        }
        self.adjacency.get_mut(&u).unwrap().insert(v, weight);
        self.adjacency.get_mut(&v).unwrap().insert(u, weight);
        Ok(())
    }

    fn validate_endpoints(&self, u: Vertex, v: Vertex) -> GraphResult<()> {
        if u == v {
            return Err("Петли в простом графе не допускаются.".into());
        }
        for x in [u, v] {
            if !self.contains_vertex(x) {
                return Err(format!("Вершина {x} отсутствует. Сначала добавьте её."));
            }
        }
        Ok(())
    }

    /// Строки v ID объявляют вершины; строки e U V [W] – рёбра.
    /// Вес по умолчанию равен 1; комментарии начинаются с #.
    /// Порядок строк произвольный: сначала обрабатываются объявления вершин.
    pub fn from_text(text: &str) -> GraphResult<Self> {
        let mut graph = Self::new();
        let mut pending = Vec::new();
        for (i, raw) in text.lines().enumerate() {
            let line = raw.split('#').next().unwrap_or("").trim();
            let words: Vec<_> = line.split_whitespace().collect();
            let line_no = i + 1;
            let error = |msg: &str| format!("Строка {line_no}: {msg}");
            if words.is_empty() {
                continue;
            }
            match words[0] {
                "v" if words.len() == 2 => {
                    let v = words[1]
                        .parse::<Vertex>()
                        .map_err(|_| error("некорректный номер вершины"))?;
                    graph.add_vertex(v).map_err(|e| error(&e))?;
                }
                "e" if words.len() == 3 || words.len() == 4 => {
                    let u = words[1]
                        .parse::<Vertex>()
                        .map_err(|_| error("некорректный номер вершины"))?;
                    let v = words[2]
                        .parse::<Vertex>()
                        .map_err(|_| error("некорректный номер вершины"))?;
                    let w = if words.len() == 4 {
                        words[3]
                            .parse::<Weight>()
                            .map_err(|_| error("вес должен быть неотрицательным целым числом"))?
                    } else {
                        1
                    };
                    pending.push((line_no, u, v, w));
                }
                _ => return Err(error("ожидается v ID или e U V [W]")),
            }
        }
        for (i, u, v, w) in pending {
            graph
                .add_edge(u, v, w)
                .map_err(|e| format!("Строка {i}: {e}"))?;
        }
        Ok(graph)
    }

    pub fn to_text(&self) -> String {
        let mut out = String::from("# Неориентированный граф\n");
        for v in self.vertices() {
            writeln!(out, "v {v}").unwrap();
        }
        for (u, v, w) in self.edges() {
            writeln!(out, "e {u} {v} {w}").unwrap();
        }
        out
    }

    pub fn load(path: impl AsRef<Path>) -> GraphResult<Self> {
        let text = fs::read_to_string(path.as_ref())
            .map_err(|e| format!("Не удалось прочитать файл: {e}"))?;
        Self::from_text(&text)
    }

    pub fn save(&self, path: impl AsRef<Path>) -> GraphResult<()> {
        fs::write(path.as_ref(), self.to_text())
            .map_err(|e| format!("Не удалось записать файл: {e}"))
    }

    /// Матрица с Option: None означает отсутствие ребра, Some(0) — реальное
    /// ребро нулевого веса. Номера строк и столбцов возвращаются отдельно.
    pub fn adjacency_matrix(&self) -> (Vec<Vertex>, Vec<Vec<Option<Weight>>>) {
        let vertices: Vec<_> = self.vertices().collect();
        let matrix = vertices
            .iter()
            .map(|&u| vertices.iter().map(|&v| self.weight(u, v)).collect())
            .collect();
        (vertices, matrix)
    }
}
