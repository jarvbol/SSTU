use eframe::egui::{
    self, pos2, vec2, Align2, Color32, ComboBox, Context, FontId, Pos2, Rect, RichText, Sense,
    Stroke, StrokeKind, Ui,
};
use graph_lab_rust::algorithms::{
    bfs, color_graph, connected_components, dfs, dijkstra, eulerian_cycle, hamiltonian_cycle,
    is_valid_coloring, metrics, ColoringStrategy, MetricMode,
};
use graph_lab_rust::graph::{Distance, Graph, GraphResult, Vertex, Weight};
use std::collections::{BTreeMap, BTreeSet};
#[cfg(not(target_arch = "wasm32"))]
use std::sync::mpsc;
use std::sync::mpsc::{Receiver, TryRecvError};
use std::time::Duration;

const ACCENT: Color32 = Color32::from_rgb(116, 168, 250);
const GREEN: Color32 = Color32::from_rgb(73, 210, 159);
const TEXT: Color32 = Color32::from_rgb(230, 236, 247);
const MUTED: Color32 = Color32::from_rgb(147, 161, 182);
const CANVAS: Color32 = Color32::from_rgb(20, 25, 35);
const PANEL: Color32 = Color32::from_rgb(29, 35, 47);
const COLORS: [Color32; 10] = [
    GREEN,
    ACCENT,
    Color32::from_rgb(246, 180, 80),
    Color32::from_rgb(182, 139, 247),
    Color32::from_rgb(239, 120, 148),
    Color32::from_rgb(58, 194, 213),
    Color32::from_rgb(192, 211, 105),
    Color32::from_rgb(239, 149, 113),
    Color32::from_rgb(147, 170, 238),
    Color32::from_rgb(219, 154, 215),
];

const EXAMPLES: [(&str, &str); 6] = [
    (
        "ЛР 1–3, 6 · исходный граф",
        include_str!("../examples/labs_1_3_6.graph"),
    ),
    (
        "ЛР 4 · взвешенный граф",
        include_str!("../examples/lab4.graph"),
    ),
    ("ЛР 5 · граф А", include_str!("../examples/lab5_a.graph")),
    ("ЛР 5 · граф Б", include_str!("../examples/lab5_b.graph")),
    (
        "Цикл из четырёх вершин",
        include_str!("../examples/cycle4.graph"),
    ),
    (
        "Компоненты связности",
        include_str!("../examples/components.graph"),
    ),
];

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Mode {
    Move,
    AddVertex,
    AddEdge,
    DeleteEdge,
}
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Job {
    Components,
    Lists,
    Matrix,
    Dfs,
    Bfs,
    Dijkstra,
    Metrics,
    Euler,
    Hamilton,
    Coloring,
}
impl Job {
    const ALL: [(Self, &'static str); 10] = [
        (Self::Components, "Компоненты связности"),
        (Self::Lists, "Списки смежности"),
        (Self::Matrix, "Матрица смежности"),
        (Self::Dfs, "DFS · обход в глубину"),
        (Self::Bfs, "BFS · обход в ширину"),
        (Self::Dijkstra, "Алгоритм Дейкстры"),
        (Self::Metrics, "Радиус и диаметр"),
        (Self::Euler, "Эйлеров цикл"),
        (Self::Hamilton, "Гамильтонов цикл"),
        (Self::Coloring, "Раскраска графа"),
    ];
    fn name(self) -> &'static str {
        Self::ALL.iter().find(|(j, _)| *j == self).unwrap().1
    }
}

#[derive(Default)]
struct Report {
    title: String,
    summary: String,
    lines: Vec<String>,
    table: Vec<Vec<String>>,
    colors: BTreeMap<Vertex, Color32>,
    tags: BTreeMap<Vertex, String>,
    path: BTreeSet<(Vertex, Vertex)>,
    traversal: Vec<Vertex>,
    legends: Vec<(Color32, String)>,
}
fn edge_key(u: Vertex, v: Vertex) -> (Vertex, Vertex) {
    (u.min(v), u.max(v))
}
fn route(vs: &[Vertex]) -> String {
    vs.iter()
        .map(ToString::to_string)
        .collect::<Vec<_>>()
        .join(" → ")
}
fn dist(d: Option<Distance>) -> String {
    d.map_or_else(|| "∞".into(), |x| x.to_string())
}
fn palette(i: usize) -> Color32 {
    if i < COLORS.len() {
        COLORS[i]
    } else {
        // Distinct hues when the number of components exceeds the base palette.
        let hue = (i as f32 * 0.618_034).fract();
        egui::ecolor::Hsva::new(hue, 0.60, 0.90, 1.0).into()
    }
}
fn make_report(
    graph: &Graph,
    job: Job,
    start: Vertex,
    target: Vertex,
    weighted: bool,
    strategy: ColoringStrategy,
) -> GraphResult<Report> {
    let mut r = Report {
        title: job.name().into(),
        ..Default::default()
    };
    match job {
        Job::Components => {
            let cs = connected_components(graph);
            r.summary = format!("Компонент: {}", cs.len());
            r.lines.push(
                match cs.len() {
                    0 => "Граф пуст.",
                    1 => "Граф связный.",
                    _ => "Граф несвязный.",
                }
                .into(),
            );
            for (i, c) in cs.iter().enumerate() {
                let color = palette(i);
                for v in c {
                    r.colors.insert(*v, color);
                }
                r.legends
                    .push((color, format!("Компонента {} · {:?}", i + 1, c)));
            }
            r.lines
                .push("Изолированная вершина — отдельная компонента. Веса не учитываются.".into());
        }
        Job::Lists => {
            r.summary = format!("{} списков", graph.vertex_count());
            for v in graph.vertices() {
                let ns = graph
                    .neighbors(v)
                    .unwrap()
                    .iter()
                    .map(|(u, w)| format!("{u}: {w}"))
                    .collect::<Vec<_>>()
                    .join(", ");
                r.lines
                    .push(format!("{v}: [{ns}]   deg = {}", graph.degree(v)?));
            }
        }
        Job::Matrix => {
            let (vs, mat) = graph.adjacency_matrix();
            r.summary = format!("{} × {}", vs.len(), vs.len());
            r.table.push(
                std::iter::once("v".to_owned())
                    .chain(vs.iter().map(ToString::to_string))
                    .collect(),
            );
            for (i, row) in mat.iter().enumerate() {
                r.table.push(
                    std::iter::once(vs[i].to_string())
                        .chain(row.iter().map(|w| w.map_or("—".into(), |x| x.to_string())))
                        .collect(),
                );
            }
            r.lines
                .push("«—» — нет ребра; 0 — реальное ребро с нулевым весом.".into());
        }
        Job::Dfs | Job::Bfs => {
            let order = if job == Job::Dfs {
                dfs(graph, start)?
            } else {
                bfs(graph, start)?
            };
            r.summary = format!("Посещено {} / {}", order.len(), graph.vertex_count());
            r.lines.push(route(&order));
            let absent: Vec<_> = graph.vertices().filter(|v| !order.contains(v)).collect();
            if !absent.is_empty() {
                r.lines.push(format!("Недостижимые: {absent:?}"));
            }
            r.lines
                .push("Номера рядом с вершинами — порядок посещения, а не путь по рёбрам.".into());
            r.traversal = order;
        }
        Job::Dijkstra => {
            let d = dijkstra(graph, start)?;
            r.summary = format!("Из вершины {start}");
            r.table.push(vec!["v".into(), "d".into(), "Путь".into()]);
            for (&v, &x) in &d.distances {
                r.tags.insert(v, dist(x));
                r.table.push(vec![
                    v.to_string(),
                    dist(x),
                    d.path_to(v).map_or("—".into(), |p| route(&p)),
                ]);
            }
            if let Some(p) = d.path_to(target) {
                r.lines
                    .push(format!("До {target}: {}", dist(d.distances[&target])));
                r.lines.push(route(&p));
                for v in &p {
                    r.colors.insert(*v, GREEN);
                }
                r.path.extend(p.windows(2).map(|w| edge_key(w[0], w[1])));
            } else {
                r.lines
                    .push(format!("Вершина {target} недостижима или не существует."));
            }
        }
        Job::Metrics => {
            let m = metrics(
                graph,
                if weighted {
                    MetricMode::Weighted
                } else {
                    MetricMode::Unweighted
                },
            )?;
            r.summary = format!("R = {}   D = {}", dist(m.radius), dist(m.diameter));
            for (&v, &e) in &m.eccentricities {
                r.tags.insert(v, dist(e));
                r.lines.push(format!("ε({v}) = {}", dist(e)));
            }
            if m.radius.is_some() {
                r.legends.push((GREEN, format!("Центр: {:?}", m.center)));
                r.legends
                    .push((ACCENT, format!("Периферия: {:?}", m.periphery)));
                // If a vertex is both central and peripheral, prioritize center.
                for v in m.periphery {
                    r.colors.insert(v, ACCENT);
                }
                for v in m.center {
                    r.colors.insert(v, GREEN);
                }
            } else {
                r.lines
                    .push("Граф несвязный; конечные метрики не определены.".into());
            }
        }
        Job::Euler | Job::Hamilton => {
            let result = if job == Job::Euler {
                eulerian_cycle(graph)
            } else {
                if graph.vertex_count() > 20 {
                    return Err("Точный перебор в оконном режиме ограничен 20 вершинами, чтобы не блокировать интерфейс. Для более крупных графов используйте консольный режим.".into());
                }
                hamiltonian_cycle(graph)
                    .ok_or_else(|| "Не найден замкнутый обход всех вершин.".into())
            };
            match result {
                Ok(p) => {
                    r.summary = "Цикл существует".into();
                    r.lines.push(route(&p));
                    r.path.extend(p.windows(2).map(|w| edge_key(w[0], w[1])));
                    for v in &p {
                        r.colors.insert(*v, GREEN);
                    }
                    r.lines.push(format!("Рёбер в цикле: {}", p.len() - 1));
                }
                Err(e) => {
                    r.summary = "Цикл не существует".into();
                    r.lines.push(e);
                }
            }
        }
        Job::Coloring => {
            let c = color_graph(graph, strategy);
            r.summary = format!("Цветов: {}", c.color_count());
            r.lines.push(format!("Порядок: {}", route(&c.order)));
            r.lines.push(format!(
                "Корректность: {}",
                if is_valid_coloring(graph, &c) {
                    "да"
                } else {
                    "нет"
                }
            ));
            for (i, vs) in c.classes() {
                let color = palette(i - 1);
                for v in &vs {
                    r.colors.insert(*v, color);
                }
                r.legends.push((color, format!("Цвет {i} · {vs:?}")));
            }
            r.lines
                .push("Жадный алгоритм не гарантирует минимального числа цветов.".into());
        }
    }
    Ok(r)
}

// Normalized positions in the canvas; all vertices can be moved manually.
fn layout(graph: &Graph) -> BTreeMap<Vertex, Pos2> {
    let comps = connected_components(graph);
    let mut p = BTreeMap::new();
    if comps.is_empty() {
        return p;
    }
    let cols = (comps.len() as f32).sqrt().ceil() as usize;
    let rows = comps.len().div_ceil(cols);
    for (i, vs) in comps.iter().enumerate() {
        let cx = (i % cols) as f32 / cols as f32 + 0.5 / cols as f32;
        let cy = (i / cols) as f32 / rows as f32 + 0.5 / rows as f32;
        for (j, &v) in vs.iter().enumerate() {
            let a =
                std::f32::consts::TAU * j as f32 / vs.len() as f32 - std::f32::consts::FRAC_PI_2;
            let rad = if vs.len() == 1 { 0.0 } else { 0.35 };
            p.insert(
                v,
                pos2(
                    cx + rad * a.cos() / cols as f32,
                    cy + rad * a.sin() / rows as f32,
                ),
            );
        }
    }
    p
}

struct App {
    graph: Graph,
    positions: BTreeMap<Vertex, Pos2>,
    example: usize,
    n: u32,
    vertex: Vertex,
    u: Vertex,
    v: Vertex,
    weight: String,
    start: Vertex,
    target: Vertex,
    weighted: bool,
    strategy: ColoringStrategy,
    mode: Mode,
    edge_first: Option<Vertex>,
    dragging: Option<Vertex>,
    show_weights: bool,
    path_file: String,
    #[cfg(target_arch = "wasm32")]
    graph_text: String,
    job: Job,
    report: Option<Report>,
    step: usize,
    status: String,
    error: bool,
    confirm: Option<Graph>,
    confirm_save: Option<String>,
    pending: Option<Receiver<GraphResult<Report>>>,
    pending_stale: bool,
}
impl App {
    fn new(graph: Graph, file: String) -> Self {
        let positions = layout(&graph);
        let first = graph.vertices().next().unwrap_or(1);
        let last = graph.vertices().last().unwrap_or(1);
        let next = graph.vertices().find(|v| *v != first).unwrap_or(first);
        let new_vertex = graph
            .vertices()
            .last()
            .unwrap_or(0)
            .checked_add(1)
            .unwrap_or_else(|| {
                (1..=Vertex::MAX)
                    .find(|v| !positions.contains_key(v))
                    .unwrap_or(0)
            });
        let example = EXAMPLES
            .iter()
            .position(|(_, text)| Graph::from_text(text).is_ok_and(|g| g == graph))
            .unwrap_or(0);
        Self {
            graph,
            positions,
            example,
            n: 6,
            vertex: new_vertex,
            u: first,
            v: next,
            weight: "1".into(),
            start: first,
            target: last,
            weighted: false,
            strategy: ColoringStrategy::LargestDegreeFirst,
            mode: Mode::Move,
            edge_first: None,
            dragging: None,
            show_weights: true,
            path_file: file,
            #[cfg(target_arch = "wasm32")]
            graph_text: String::new(),
            job: Job::Components,
            report: None,
            step: 0,
            status: "Готово к работе".into(),
            error: false,
            confirm: None,
            confirm_save: None,
            pending: None,
            pending_stale: false,
        }
    }
    fn status(&mut self, msg: impl Into<String>, error: bool) {
        self.status = msg.into();
        self.error = error;
    }
    fn set_graph(&mut self, graph: Graph) {
        self.graph = graph;
        self.pending_stale = true;
        self.positions = layout(&self.graph);
        self.report = None;
        self.edge_first = None;
        self.dragging = None;
        self.start = self.graph.vertices().next().unwrap_or(1);
        self.target = self.graph.vertices().last().unwrap_or(1);
        self.u = self.start;
        self.v = self
            .graph
            .vertices()
            .find(|v| *v != self.u)
            .unwrap_or(self.u);
        self.vertex = self.next_vertex();
        self.status("Граф загружен", false);
        if self.job == Job::Components {
            self.run();
        }
    }
    fn replace(&mut self, graph: Graph) {
        if self.graph.vertex_count() == 0 {
            self.set_graph(graph);
        } else {
            self.confirm = Some(graph);
        }
    }
    fn next_vertex(&self) -> Vertex {
        self.graph
            .vertices()
            .last()
            .and_then(|v| v.checked_add(1))
            .unwrap_or_else(|| {
                (1..=Vertex::MAX)
                    .find(|v| !self.graph.contains_vertex(*v))
                    .unwrap_or(0)
            })
    }
    fn changed(&mut self, result: GraphResult<()>, success: &str) {
        match result {
            Ok(()) => {
                self.report = None;
                self.pending_stale = true;
                self.step = 0;
                if self.job == Job::Components {
                    self.run();
                }
                self.status(success, false);
            }
            Err(e) => self.status(e, true),
        }
    }
    fn add_at(&mut self, v: Vertex, p: Pos2) {
        let result = self.graph.add_vertex(v);
        if result.is_ok() {
            self.positions.insert(v, p);
            self.vertex = self.next_vertex();
            if self.graph.vertex_count() == 1 {
                self.start = v;
                self.target = v;
                self.u = v;
                self.v = v;
            }
        }
        self.changed(result, "Вершина добавлена");
    }
    fn remove_vertex(&mut self) {
        let result = self.graph.remove_vertex(self.vertex);
        if result.is_ok() {
            self.positions.remove(&self.vertex);
            self.edge_first = None;
            self.dragging = None;
            let first = self.graph.vertices().next().unwrap_or(1);
            if !self.graph.contains_vertex(self.start) {
                self.start = first;
            }
            if !self.graph.contains_vertex(self.target) {
                self.target = first;
            }
            if !self.graph.contains_vertex(self.u) {
                self.u = first;
            }
            if !self.graph.contains_vertex(self.v) {
                self.v = first;
            }
        }
        self.changed(result, "Вершина удалена");
    }
    fn edit_edge(&mut self, mode: Mode) {
        let result = if mode == Mode::DeleteEdge {
            self.graph.remove_edge(self.u, self.v)
        } else {
            match self.weight.trim().parse::<Weight>() {
                Ok(weight) if mode == Mode::AddEdge => self.graph.add_edge(self.u, self.v, weight),
                Ok(weight) => self.graph.set_weight(self.u, self.v, weight),
                Err(_) => Err("Вес должен быть целым неотрицательным числом (u64).".into()),
            }
        };
        self.changed(result, "Рёбра обновлены");
    }
    fn run(&mut self) {
        #[cfg(target_arch = "wasm32")]
        if self.job == Job::Hamilton && self.graph.vertex_count() > 10 {
            self.accept_report(Err("В веб-версии точный поиск ограничен 10 вершинами. Для больших графов используйте desktop-версию.".into()));
            return;
        }
        #[cfg(not(target_arch = "wasm32"))]
        if self.job == Job::Hamilton {
            if self.pending.is_some() {
                self.status("Поиск уже выполняется", true);
                return;
            }
            if self.graph.vertex_count() > 20 {
                self.accept_report(Err(
                    "Для точного поиска более чем на 20 вершинах используйте консольный режим."
                        .into(),
                ));
                return;
            }
            let (tx, rx) = mpsc::channel();
            let graph = self.graph.clone();
            self.pending = Some(rx);
            self.pending_stale = false;
            self.report = None;
            self.step = 0;
            self.status("Поиск гамильтонова цикла…", false);
            std::thread::spawn(move || {
                let _ = tx.send(make_report(
                    &graph,
                    Job::Hamilton,
                    0,
                    0,
                    false,
                    ColoringStrategy::FirstFit,
                ));
            });
            return;
        }
        self.pending_stale = true;
        self.accept_report(make_report(
            &self.graph,
            self.job,
            self.start,
            self.target,
            self.weighted,
            self.strategy,
        ));
    }
    fn accept_report(&mut self, result: GraphResult<Report>) {
        match result {
            Ok(r) => {
                self.step = r.traversal.len();
                self.report = Some(r);
                self.status("Расчёт завершён", false);
            }
            Err(e) => {
                self.report = None;
                self.status(e, true);
            }
        }
    }
    fn poll(&mut self, ctx: &Context) {
        let Some(rx) = &self.pending else {
            return;
        };
        match rx.try_recv() {
            Ok(result) => {
                self.pending = None;
                if !self.pending_stale {
                    self.accept_report(result);
                }
            }
            Err(TryRecvError::Empty) => ctx.request_repaint_after(Duration::from_millis(100)),
            Err(TryRecvError::Disconnected) => {
                self.pending = None;
                if !self.pending_stale {
                    self.status("Поиск прерван", true);
                }
            }
        }
    }
    #[cfg(not(target_arch = "wasm32"))]
    fn save_file(&mut self, path: &str) {
        match self.graph.save(path) {
            Ok(()) => self.status("Файл сохранён", false),
            Err(e) => self.status(e, true),
        }
    }
    #[cfg(not(target_arch = "wasm32"))]
    fn load_file(&mut self, path: &str) {
        match Graph::load(path) {
            Ok(g) => {
                self.path_file = path.into();
                self.replace(g);
            }
            Err(e) => self.status(e, true),
        }
    }
    fn side(&mut self, ui: &mut Ui) {
        egui::ScrollArea::vertical().auto_shrink([false,false]).show(ui,|ui|{
            ui.heading("Граф");
            ui.label(RichText::new("ГОТОВЫЕ ПРИМЕРЫ").small().color(MUTED));
            ComboBox::from_id_salt("example").selected_text(EXAMPLES[self.example].0).width(ui.available_width()-8.0).show_ui(ui,|ui|{
                for (i,(name,_)) in EXAMPLES.iter().enumerate(){ui.selectable_value(&mut self.example,i,*name);}
            });
            if wide_button(ui,"Загрузить пример",false){self.replace(Graph::from_text(EXAMPLES[self.example].1).unwrap());}
            ui.add_space(6.0);
            ui.horizontal(|ui|{ui.label("Вершин");ui.add(egui::DragValue::new(&mut self.n).range(0..=1000));if ui.button("Создать").clicked(){self.replace(Graph::with_vertices(self.n));}});
            ui.separator();
            ui.heading("Редактор");
            ui.horizontal_wrapped(|ui|{
                for (m,label) in [(Mode::Move,"Перемещение"),(Mode::AddVertex,"+ Вершина"),(Mode::AddEdge,"+ Ребро"),(Mode::DeleteEdge,"− Ребро")]{
                    if ui.selectable_value(&mut self.mode,m,label).changed(){self.edge_first=None;self.dragging=None;}
                }
            });
            ui.label(RichText::new(match self.mode {
                Mode::Move=>"Перетаскивайте вершины мышью.",
                Mode::AddVertex=>"Нажмите на пустое место поля.",
                Mode::AddEdge=>"Поочерёдно нажмите две вершины.",
                Mode::DeleteEdge=>"Выберите концы удаляемого ребра.",
            }).small().color(MUTED));
            ui.horizontal(|ui|{ui.label("ID");ui.add(egui::DragValue::new(&mut self.vertex));if ui.button("+").clicked(){let v=self.vertex;self.add_at(v,pos2(0.5,0.5));}
                if ui.button("Удалить").clicked(){self.remove_vertex();}});
            ui.horizontal(|ui|{
                ui.label("U");ui.add(egui::DragValue::new(&mut self.u));ui.label("V");ui.add(egui::DragValue::new(&mut self.v));
            });
            ui.horizontal(|ui|{ui.label("Вес");ui.add(egui::TextEdit::singleline(&mut self.weight).desired_width(125.0));});
            ui.horizontal_wrapped(|ui|{
                if ui.button("Добавить").clicked(){self.edit_edge(Mode::AddEdge);}
                if ui.button("Удалить").clicked(){self.edit_edge(Mode::DeleteEdge);}
                if ui.button("Вес").on_hover_text("Изменить вес существующего ребра").clicked(){self.edit_edge(Mode::Move);}
            });
            ui.separator();
            ui.heading("Файлы");
            #[cfg(not(target_arch = "wasm32"))]
            {
            ui.add(egui::TextEdit::singleline(&mut self.path_file).hint_text("Путь к файлу .graph").desired_width(f32::INFINITY));
            ui.horizontal(|ui|{
                if ui.button("Открыть").clicked(){let p=self.path_file.clone();self.load_file(&p);}
                if ui.button("Сохранить").clicked(){
                    if self.path_file.trim().is_empty(){self.status("Укажите путь к файлу .graph",true);}
                    else if std::path::Path::new(&self.path_file).exists(){self.confirm_save=Some(self.path_file.clone());}
                    else{let p=self.path_file.clone();self.save_file(&p);}
                }
            });
            ui.label(RichText::new("Можно перетащить файл .graph на окно. Сохранение записывает файл по указанному пути.").small().color(MUTED));
            }
            #[cfg(target_arch = "wasm32")]
            {
                ui.label(RichText::new("Вставьте текст .graph или перетащите файл в окно.").small().color(MUTED));
                ui.add(egui::TextEdit::multiline(&mut self.graph_text).desired_width(f32::INFINITY).desired_rows(5).hint_text("v 1\nv 2\ne 1 2 1"));
                ui.horizontal_wrapped(|ui| {
                    if ui.button("Импорт").clicked() {
                        match Graph::from_text(&self.graph_text) {
                            Ok(graph) => self.replace(graph),
                            Err(e) => self.status(e, true),
                        }
                    }
                    if ui.button("Экспорт в текст").clicked() {
                        self.graph_text = self.graph.to_text();
                        self.status("Текст графа подготовлен; его можно скопировать", false);
                    }
                });
            }
        });
    }
    fn results(&mut self, ui: &mut Ui) {
        egui::ScrollArea::vertical().auto_shrink([false,false]).show(ui,|ui|{
            ui.heading("Алгоритмы");
            ComboBox::from_id_salt("job").selected_text(self.job.name()).width(ui.available_width()-8.0).show_ui(ui,|ui|{
                for (j,label) in Job::ALL {ui.selectable_value(&mut self.job,j,label);}
            });
            if self.job==Job::Components{ui.label(RichText::new("ИНДИВИДУАЛЬНОЕ ЗАДАНИЕ").small().color(GREEN));}
            if matches!(self.job,Job::Dfs|Job::Bfs|Job::Dijkstra){
                ui.horizontal(|ui|{ui.label("Начало");ui.add(egui::DragValue::new(&mut self.start));});
            }
            if self.job==Job::Dijkstra{ui.horizontal(|ui|{ui.label("Цель");ui.add(egui::DragValue::new(&mut self.target));});}
            if self.job==Job::Metrics{ui.checkbox(&mut self.weighted,"Учитывать веса");}
            if self.job==Job::Coloring{
                let items=[(ColoringStrategy::FirstFit,"First Fit"),(ColoringStrategy::LargestDegreeFirst,"LDF"),
                    (ColoringStrategy::SaturationDegreeOrdering,"SatDO"),(ColoringStrategy::IncidenceDegreeOrdering,"IDO"),
                    (ColoringStrategy::SmallestDegreeLast,"SDL")];
                ComboBox::from_id_salt("strategy").selected_text(items.iter().find(|(s,_)|*s==self.strategy).unwrap().1).show_ui(ui,|ui|{
                    for (s,label) in items{ui.selectable_value(&mut self.strategy,s,label);}
                });
            }
            if wide_button(ui,"Выполнить алгоритм",true){self.run();}
            if self.report.is_some() && wide_button(ui,"Сбросить подсветку",false){self.report=None;self.pending_stale=true;}
            if self.pending.is_some(){ui.horizontal(|ui|{ui.spinner();ui.label("Поиск гамильтонова цикла…");});}
            ui.separator();
            ui.heading("Результат");
            if let Some(r)=&self.report{
                ui.label(RichText::new(&r.title).color(MUTED));
                ui.label(RichText::new(&r.summary).size(22.0).strong().color(GREEN));
                if !r.traversal.is_empty(){
                    ui.add(egui::Slider::new(&mut self.step,0..=r.traversal.len()).text("Шаг обхода"));
                    ui.horizontal(|ui|{if ui.button("◀").clicked(){self.step=self.step.saturating_sub(1);}
                if ui.button("▶").clicked(){self.step=(self.step+1).min(r.traversal.len());}
                if ui.button("Весь обход").clicked(){self.step=r.traversal.len();}});
                }
                for (c,label) in &r.legends{ui.horizontal(|ui|{let (rec,_)=ui.allocate_exact_size(vec2(12.0,12.0),Sense::hover());ui.painter().circle_filled(rec.center(),6.0,*c);ui.label(label);});}
                for line in &r.lines{ui.label(line);}
                if !r.table.is_empty(){egui::ScrollArea::horizontal().id_salt("data").show(ui,|ui|{
                    egui::Grid::new("result_table").striped(true).spacing(vec2(12.0,7.0)).show(ui,|ui|{
                        for (i,row) in r.table.iter().enumerate(){for cell in row{ui.label(if i==0{RichText::new(cell).strong().color(ACCENT)}else{RichText::new(cell)});}ui.end_row();}
                    });
                });}
            }else{ui.label(RichText::new("Выберите алгоритм и нажмите «Выполнить алгоритм». Результат появится здесь и на графе.").color(MUTED));}
        });
    }
    fn canvas(&mut self, ui: &mut Ui) {
        ui.horizontal(|ui| {
            ui.heading("Рабочее поле");
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if ui.button("Разместить заново").clicked() {
                    self.positions = layout(&self.graph);
                }
                ui.checkbox(&mut self.show_weights, "Веса");
            });
        });
        ui.add_space(5.0);
        let (rect, response) = ui.allocate_exact_size(
            ui.available_size().max(vec2(120.0, 120.0)),
            Sense::click_and_drag(),
        );
        let painter = ui.painter_at(rect);
        painter.rect_filled(rect, 12.0, CANVAS);
        let inset = rect.shrink(30.0);
        let to_screen = |p: Pos2| {
            pos2(
                inset.left() + inset.width() * p.x,
                inset.top() + inset.height() * p.y,
            )
        };
        let normalized = |p: Pos2| {
            pos2(
                ((p.x - inset.left()) / inset.width()).clamp(0.0, 1.0),
                ((p.y - inset.top()) / inset.height()).clamp(0.0, 1.0),
            )
        };
        let radius =
            (inset.size().min_elem() / (self.graph.vertex_count().max(1) as f32).sqrt() / 5.0)
                .clamp(8.0, 23.0);
        // Background dot grid.
        let mut x = rect.left() + 16.0;
        while x < rect.right() {
            let mut y = rect.top() + 16.0;
            while y < rect.bottom() {
                painter.circle_filled(pos2(x, y), 0.85, Color32::from_gray(48));
                y += 24.0;
            }
            x += 24.0;
        }
        let hit = |p: Pos2, positions: &BTreeMap<Vertex, Pos2>| {
            positions
                .iter()
                .filter_map(|(&v, &xy)| {
                    let d = to_screen(xy).distance(p);
                    (d <= radius + 5.0).then_some((v, d))
                })
                .min_by(|a, b| a.1.total_cmp(&b.1))
                .map(|(v, _)| v)
        };
        if let Some(p) = response.interact_pointer_pos() {
            if self.mode == Mode::Move {
                if response.drag_started() {
                    let origin = ui.input(|i| i.pointer.press_origin()).unwrap_or(p);
                    self.dragging = hit(origin, &self.positions);
                }
                if response.dragged() {
                    if let Some(v) = self.dragging {
                        self.positions.insert(v, normalized(p));
                    }
                }
                if response.drag_stopped() {
                    self.dragging = None;
                }
                if response.clicked() {
                    if let Some(v) = hit(p, &self.positions) {
                        self.vertex = v;
                        self.start = v;
                        self.u = v;
                    }
                }
            } else if response.clicked() {
                let selected = hit(p, &self.positions);
                match self.mode {
                    Mode::AddVertex if selected.is_none() => {
                        self.add_at(self.next_vertex(), normalized(p))
                    }
                    Mode::AddEdge | Mode::DeleteEdge => {
                        if let Some(v) = selected {
                            if let Some(u) = self.edge_first.take() {
                                self.u = u;
                                self.v = v;
                                self.edit_edge(self.mode);
                            } else {
                                self.edge_first = Some(v);
                                self.u = v;
                                self.status(format!("Вершина {v} выбрана. Укажите вторую."), false);
                            }
                        }
                    }
                    _ => {}
                }
            }
        }
        // Edges below vertices.
        for (u, v, w) in self.graph.edges() {
            let a = to_screen(self.positions[&u]);
            let b = to_screen(self.positions[&v]);
            let lit = self
                .report
                .as_ref()
                .is_some_and(|r| r.path.contains(&edge_key(u, v)));
            painter.line_segment(
                [a, b],
                Stroke::new(
                    if lit { 4.0_f32 } else { 1.8_f32 },
                    if lit {
                        GREEN
                    } else {
                        Color32::from_rgb(104, 126, 155)
                    },
                ),
            );
            if self.show_weights {
                let middle = a.lerp(b, 0.5);
                let galley =
                    painter.layout_no_wrap(w.to_string(), FontId::proportional(12.0), TEXT);
                let lab = Rect::from_center_size(middle, galley.size() + vec2(10.0, 5.0));
                painter.rect_filled(lab, 5.0, PANEL);
                painter.galley(lab.center() - galley.size() / 2.0, galley, TEXT);
            }
        }
        for (&v, &p) in &self.positions {
            let c = to_screen(p);
            let mut color = self
                .report
                .as_ref()
                .and_then(|r| r.colors.get(&v).copied())
                .unwrap_or(ACCENT);
            let mut tag = self.report.as_ref().and_then(|r| r.tags.get(&v).cloned());
            if let Some(r) = &self.report {
                if let Some(i) = r.traversal.iter().take(self.step).position(|x| *x == v) {
                    color = GREEN;
                    tag = Some(format!("#{}", i + 1));
                }
            }
            if self.edge_first == Some(v) || self.dragging == Some(v) {
                painter.circle_stroke(c, radius + 5.0, Stroke::new(3.0_f32, GREEN));
            }
            painter.circle_filled(c, radius + 2.0, color.gamma_multiply(0.25));
            painter.circle_filled(c, radius, color);
            painter.circle_stroke(
                c,
                radius,
                Stroke::new(1.0_f32, Color32::from_white_alpha(150)),
            );
            painter.text(
                c,
                Align2::CENTER_CENTER,
                v.to_string(),
                FontId::proportional(radius.min(17.0)),
                Color32::from_rgb(14, 24, 37),
            );
            if let Some(t) = tag {
                painter.text(
                    c + vec2(0.0, radius + 8.0),
                    Align2::CENTER_TOP,
                    t,
                    FontId::proportional(13.0),
                    TEXT,
                );
            }
        }
        if self.graph.vertex_count() == 0 {
            painter.text(
                rect.center(),
                Align2::CENTER_CENTER,
                "Создайте граф или загрузите пример",
                FontId::proportional(18.0),
                MUTED,
            );
        }
        painter.rect_stroke(
            rect,
            12.0,
            Stroke::new(1.0_f32, Color32::from_gray(55)),
            StrokeKind::Inside,
        );
    }
}
fn wide_button(ui: &mut Ui, label: &str, primary: bool) -> bool {
    let mut b = egui::Button::new(RichText::new(label).color(if primary {
        Color32::from_rgb(18, 28, 44)
    } else {
        TEXT
    }))
    .min_size(vec2(ui.available_width(), 30.0));
    if primary {
        b = b.fill(ACCENT);
    }
    ui.add(b).clicked()
}
impl App {
    fn render(&mut self, ctx: &Context) {
        self.poll(ctx);
        let dropped = ctx.input(|i| i.raw.dropped_files.clone());
        for file in dropped {
            #[cfg(target_arch = "wasm32")]
            if let Some(bytes) = file.bytes {
                match std::str::from_utf8(bytes.as_ref()) {
                    Ok(text) => match Graph::from_text(text) {
                        Ok(graph) => self.replace(graph),
                        Err(e) => self.status(e, true),
                    },
                    Err(_) => self.status("Ожидается файл .graph в UTF-8", true),
                }
                break;
            }
            #[cfg(not(target_arch = "wasm32"))]
            if let Some(p) = file.path {
                self.load_file(&p.to_string_lossy());
                break;
            }
        }
        egui::TopBottomPanel::top("header").show(ctx, |ui| {
            ui.add_space(8.0);
            ui.horizontal(|ui| {
                ui.vertical(|ui| {
                    ui.label(RichText::new("GRAPH LAB").size(21.0).strong().color(ACCENT));
                    ui.label(
                        RichText::new("Прикладные аспекты теории графов")
                            .small()
                            .color(MUTED),
                    );
                });
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    ui.vertical(|ui| {
                        ui.label(RichText::new("Большаков Валентин · Б1-ИФСТ-32").strong());
                        ui.label(RichText::new("СГТУ · 2026").small().color(MUTED));
                    });
                });
            });
            ui.add_space(8.0);
        });
        egui::TopBottomPanel::bottom("status").show(ctx, |ui| {
            ui.horizontal(|ui| {
                ui.label(
                    RichText::new(format!(
                        "Вершины: {}     Рёбра: {}",
                        self.graph.vertex_count(),
                        self.graph.edge_count()
                    ))
                    .strong()
                    .color(ACCENT),
                );
                ui.separator();
                ui.label(RichText::new(&self.status).color(if self.error {
                    Color32::LIGHT_RED
                } else {
                    MUTED
                }));
            });
        });
        egui::SidePanel::left("editor")
            .resizable(true)
            .default_width(244.0)
            .min_width(225.0)
            .max_width((ctx.screen_rect().width() * 0.28).max(225.0))
            .show(ctx, |ui| self.side(ui));
        egui::SidePanel::right("analysis")
            .resizable(true)
            .default_width(325.0)
            .min_width(270.0)
            .max_width((ctx.screen_rect().width() * 0.40).max(270.0))
            .show(ctx, |ui| self.results(ui));
        egui::CentralPanel::default().show(ctx, |ui| self.canvas(ui));
        if self.confirm.is_some() {
            let mut decision = None;
            egui::Modal::new(egui::Id::new("replace_graph")).show(ctx, |ui| {
                ui.heading("Заменить текущий граф?");
                ui.label("Несохранённые изменения текущего графа будут потеряны.");
                ui.horizontal(|ui| {
                    if ui.button("Отмена").clicked() {
                        decision = Some(false);
                    }
                    if ui.button("Заменить").clicked() {
                        decision = Some(true);
                    }
                });
            });
            if let Some(yes) = decision {
                let g = self.confirm.take().unwrap();
                if yes {
                    self.set_graph(g);
                }
            }
        }
        #[cfg(not(target_arch = "wasm32"))]
        if let Some(path) = self.confirm_save.clone() {
            let mut decision = None;
            egui::Modal::new(egui::Id::new("overwrite_file")).show(ctx, |ui| {
                ui.heading("Перезаписать файл?");
                ui.label(&path);
                ui.horizontal(|ui| {
                    if ui.button("Отмена").clicked() {
                        decision = Some(false);
                    }
                    if ui.button("Перезаписать").clicked() {
                        decision = Some(true);
                    }
                });
            });
            if let Some(yes) = decision {
                self.confirm_save = None;
                if yes {
                    self.save_file(&path);
                }
            }
        }
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &Context, _frame: &mut eframe::Frame) {
        self.render(ctx);
    }
}
fn setup(ctx: &Context) {
    let mut style = (*ctx.style()).clone();
    style.visuals = egui::Visuals::dark();
    style.visuals.panel_fill = PANEL;
    style.visuals.window_fill = PANEL;
    style.visuals.override_text_color = Some(TEXT);
    style.visuals.selection.bg_fill = Color32::from_rgb(53, 84, 126);
    style.spacing.item_spacing = vec2(7.0, 8.0);
    style.spacing.button_padding = vec2(9.0, 5.0);
    ctx.set_style(style);
}
#[cfg(not(target_arch = "wasm32"))]
fn main() -> eframe::Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.iter().any(|a| a == "--help" || a == "-h") {
        println!("cargo run -- [путь к файлу.graph]\nОткрывает оконное приложение. Без аргументов — пример ЛР 1–3, 6.\nКонсоль: cargo run --bin graph_lab_rust");
        return Ok(());
    }
    if args.len() > 1 {
        eprintln!("Ожидается не более одного пути к файлу .graph");
        std::process::exit(2);
    }
    let file = args.first().cloned().unwrap_or_default();
    let graph = if file.is_empty() {
        Graph::from_text(EXAMPLES[0].1).unwrap()
    } else {
        match Graph::load(&file) {
            Ok(g) => g,
            Err(e) => {
                eprintln!("Ошибка: {e}");
                std::process::exit(1);
            }
        }
    };
    eframe::run_native(
        "Graph Lab — СГТУ",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default()
                .with_inner_size([1280.0, 800.0])
                .with_min_inner_size([960.0, 620.0]),
            ..Default::default()
        },
        Box::new(move |cc| {
            setup(&cc.egui_ctx);
            let mut app = App::new(graph, file);
            app.run();
            Ok(Box::new(app))
        }),
    )
}

#[cfg(target_arch = "wasm32")]
fn main() {
    use eframe::wasm_bindgen::JsCast as _;
    let document = web_sys::window().expect("window").document().expect("document");
    let canvas = document.get_element_by_id("graph_canvas")
        .expect("graph_canvas").dyn_into::<web_sys::HtmlCanvasElement>()
        .expect("canvas element");
    wasm_bindgen_futures::spawn_local(async move {
        let result = eframe::WebRunner::new().start(
            canvas,
            eframe::WebOptions::default(),
            Box::new(|cc| {
                setup(&cc.egui_ctx);
                let graph = Graph::from_text(EXAMPLES[0].1).unwrap();
                let mut app = App::new(graph, String::new());
                app.run();
                Ok(Box::new(app))
            }),
        ).await;
        if let Some(loading) = document.get_element_by_id("loading") {
            match result {
                Ok(()) => loading.remove(),
                Err(err) => loading.set_text_content(Some(&format!("Не удалось открыть приложение: {err:?}"))),
            }
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn component_report_matches_demo() {
        let g = Graph::from_text(EXAMPLES[5].1).unwrap();
        let r = make_report(&g, Job::Components, 1, 6, false, ColoringStrategy::FirstFit).unwrap();
        assert_eq!(r.legends.len(), 3);
        assert_eq!(r.colors[&1], r.colors[&3]);
        assert_ne!(r.colors[&1], r.colors[&6]);
    }
    #[test]
    fn all_reports_available() {
        let g = Graph::from_text(EXAMPLES[4].1).unwrap();
        for (job, _) in Job::ALL {
            let r =
                make_report(&g, job, 1, 3, false, ColoringStrategy::LargestDegreeFirst).unwrap();
            assert!(!r.summary.is_empty());
        }
    }
    #[test]
    fn layout_covers_every_vertex() {
        let g = Graph::from_text(EXAMPLES[5].1).unwrap();
        let p = layout(&g);
        assert_eq!(p.len(), g.vertex_count());
        for pt in p.values() {
            assert!((0.0..=1.0).contains(&pt.x) && (0.0..=1.0).contains(&pt.y));
        }
    }
    #[test]
    fn component_result_updates_on_edit() {
        let mut app = App::new(Graph::from_text(EXAMPLES[5].1).unwrap(), String::new());
        app.run();
        assert_eq!(app.report.as_ref().unwrap().summary, "Компонент: 3");
        app.u = 3;
        app.v = 4;
        app.weight = "0".into();
        app.edit_edge(Mode::AddEdge);
        assert_eq!(app.graph.weight(3, 4), Some(0));
        assert_eq!(app.report.as_ref().unwrap().summary, "Компонент: 2");
        app.edit_edge(Mode::DeleteEdge);
        assert_eq!(app.report.as_ref().unwrap().summary, "Компонент: 3");
    }
    #[test]
    fn headless_gui_renders_all_views() {
        let ctx = Context::default();
        setup(&ctx);
        let mut app = App::new(Graph::from_text(EXAMPLES[5].1).unwrap(), String::new());
        for (job, _) in Job::ALL {
            app.job = job;
            app.report = Some(make_report(&app.graph, job, 1, 5, false, app.strategy).unwrap());
            app.step = app.report.as_ref().unwrap().traversal.len();
            let input = egui::RawInput {
                screen_rect: Some(Rect::from_min_size(Pos2::ZERO, vec2(1280.0, 800.0))),
                ..Default::default()
            };
            let output = ctx.run(input, |ctx| app.render(ctx));
            let primitives = ctx.tessellate(output.shapes, output.pixels_per_point);
            assert!(!primitives.is_empty(), "failed to render {job:?}");
        }
    }
    #[test]
    fn empty_graph_and_exact_weight() {
        let mut app = App::new(Graph::new(), String::new());
        assert_eq!(app.vertex, 1);
        app.add_at(1, pos2(0.2, 0.2));
        app.add_at(2, pos2(0.8, 0.8));
        app.u = 1;
        app.v = 2;
        app.weight = u64::MAX.to_string();
        app.edit_edge(Mode::AddEdge);
        assert_eq!(app.graph.weight(1, 2), Some(u64::MAX));
    }
}
