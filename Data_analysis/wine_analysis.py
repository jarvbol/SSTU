"""
Комплексный анализ данных о качестве вина (red & white)
Этапы:
1. Предобработка
2. Регрессионный анализ (логистическая регрессия)
3. Факторный анализ
4. Кластерный анализ на факторах
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    accuracy_score, classification_report, confusion_matrix,
    roc_auc_score, roc_curve, silhouette_score
)
from sklearn.decomposition import FactorAnalysis, PCA
from sklearn.cluster import KMeans
from factor_analyzer import FactorAnalyzer, calculate_kmo, calculate_bartlett_sphericity
import warnings
warnings.filterwarnings('ignore')

# === 0. Настройки ===
plt.style.use('seaborn-v0_8')
sns.set(font_scale=1.0)
pd.set_option('display.max_columns', None)

# === 1. ЗАГРУЗКА И ОБЪЕДИНЕНИЕ ДАННЫХ ===
print("=== 1. Загрузка данных ===")
red = pd.read_csv('dataset/winequality-red.csv', sep=';')
white = pd.read_csv('dataset/winequality-white.csv', sep=';')
red['type'] = 'red'
white['type'] = 'white'
df = pd.concat([red, white], ignore_index=True)
print(f"Общий датасет: {df.shape}")

# === 2. ПРЕДОБРАБОТКА ===
print("\n=== 2. Предобработка ===")

# 2.1 Пропуски
print("Пропущенные значения:")
print(df.isnull().sum()[df.isnull().sum() > 0])
for col in df.columns:
    if df[col].isnull().any():
        df[col] = df.groupby('type')[col].transform(lambda x: x.fillna(x.mean()))

# 2.2 Выбросы (IQR метод)
def remove_outliers_iqr(df, col):
    Q1 = df[col].quantile(0.25)
    Q3 = df[col].quantile(0.75)
    IQR = Q3 - Q1
    lower = Q1 - 1.5 * IQR
    upper = Q3 + 1.5 * IQR
    return df[(df[col] >= lower) & (df[col] <= upper)]

numeric_cols = df.select_dtypes(include=[np.number]).columns.drop(['quality'])
for col in numeric_cols:
    df = remove_outliers_iqr(df, col)
print(f"После удаления выбросов: {df.shape}")

# 2.3 Распределения (пример для alcohol)
fig, axes = plt.subplots(2, 2, figsize=(12, 8))
sns.histplot(df['alcohol'], kde=True, ax=axes[0,0])
axes[0,0].set_title('Alcohol Distribution')
from scipy import stats
stats.probplot(df['alcohol'], dist="norm", plot=axes[0,1])
axes[0,1].set_title('Q-Q Plot (Alcohol)')

sns.histplot(df['residual sugar'], kde=True, ax=axes[1,0])
axes[1,0].set_title('Residual Sugar Distribution')
stats.probplot(df['residual sugar'], dist="norm", plot=axes[1,1])
axes[1,1].set_title('Q-Q Plot (Residual Sugar)')
plt.tight_layout()
plt.show()

# Лог-трансформация для сильно скошенных признаков
df['residual sugar'] = np.log1p(df['residual sugar'])

# 2.4 Новые признаки
df['total_acidity'] = df['fixed acidity'] + df['volatile acidity'] + df['citric acid']
df['sulfur_dioxide_ratio'] = df['free sulfur dioxide'] / (df['total sulfur dioxide'] + 1e-6)

# 2.5 Кодирование
df_encoded = pd.get_dummies(df, columns=['type'], drop_first=True)  # type_red → 1, type_white → 0

# 2.6 Корреляционный анализ
target = 'quality'
features_all = [col for col in df_encoded.columns if col not in [target]]
corr_matrix = df_encoded[features_all + [target]].corr()
plt.figure(figsize=(12, 10))
sns.heatmap(corr_matrix, annot=False, cmap='coolwarm', center=0)
plt.title('Корреляционная матрица')
plt.show()

# === 3. РЕГРЕССИОННЫЙ АНАЛИЗ (ЛОГИСТИЧЕСКАЯ РЕГРЕССИЯ) ===
print("\n=== 3. Логистическая регрессия ===")

df_encoded['high_quality'] = (df_encoded['quality'] >= 7).astype(int)

# Оставим признаки с |корреляция с другими| < 0.7
def select_low_corr_features(corr, threshold=0.7):
    cols = corr.columns.tolist()
    selected = []
    for i, col in enumerate(cols):
        if col == target or col == 'high_quality':
            continue
        too_corr = False
        for sel in selected:
            if abs(corr.loc[col, sel]) > threshold:
                too_corr = True
                break
        if not too_corr:
            selected.append(col)
    return selected

corr_X = df_encoded[features_all].corr()
selected_features = select_low_corr_features(corr_X, threshold=0.7)
print(f"Отобранные предикторы ({len(selected_features)}): {selected_features}")

X = df_encoded[selected_features]
y = df_encoded['high_quality']

# Масштабирование
scaler = StandardScaler()
X_scaled = scaler.fit_transform(X)

# Разделение
X_train, X_test, y_train, y_test = train_test_split(X_scaled, y, test_size=0.2, random_state=42, stratify=y)

# Модель
log_reg = LogisticRegression(random_state=42, max_iter=1000)
log_reg.fit(X_train, y_train)
y_pred = log_reg.predict(X_test)
y_proba = log_reg.predict_proba(X_test)[:, 1]

# Оценка
print("Accuracy:", accuracy_score(y_test, y_pred))
print("ROC-AUC:", roc_auc_score(y_test, y_proba))
print("\nClassification Report:")
print(classification_report(y_test, y_pred))

# Визуализация ROC
fpr, tpr, _ = roc_curve(y_test, y_proba)
plt.figure(figsize=(6, 5))
plt.plot(fpr, tpr, label=f'ROC Curve (AUC = {roc_auc_score(y_test, y_proba):.2f})')
plt.plot([0,1], [0,1], 'k--')
plt.xlabel('False Positive Rate')
plt.ylabel('True Positive Rate')
plt.title('ROC Curve')
plt.legend()
plt.grid()
plt.show()

# === 4. ФАКТОРНЫЙ АНАЛИЗ ===
print("\n=== 4. Факторный анализ ===")

# Исходные признаки БЕЗ целевой переменной и без high_quality
fa_features = [col for col in df_encoded.columns if col not in ['quality', 'high_quality']]
X_fa = df_encoded[fa_features].copy()

# Стандартизация
X_fa_scaled = StandardScaler().fit_transform(X_fa)

# Проверка пригодности
kmo_all, kmo_model = calculate_kmo(X_fa_scaled)
bartlett_chi2, bartlett_p = calculate_bartlett_sphericity(X_fa_scaled)
print(f"KMO: {kmo_model:.3f} (должно быть > 0.6)")
print(f"Bartlett’s test p-value: {bartlett_p:.2e} (должно быть < 0.05)")

# Определение числа факторов (по собственным значениям)
fa_prelim = FactorAnalyzer(rotation=None)
fa_prelim.fit(X_fa_scaled)
ev, _ = fa_prelim.get_eigenvalues()
n_factors = sum(ev > 1)
print(f"Рекомендуемое число факторов: {n_factors}")

# Факторный анализ с вращением
fa = FactorAnalyzer(n_factors=n_factors, rotation='varimax', method='minres')
fa.fit(X_fa_scaled)

# Факторные нагрузки
loadings = pd.DataFrame(
    fa.loadings_,
    index=fa_features,
    columns=[f'Factor_{i+1}' for i in range(n_factors)]
)
print("\nФакторные нагрузки:")
print(loadings.round(3))

# Визуализация
plt.figure(figsize=(10, 8))
sns.heatmap(loadings, annot=True, cmap='coolwarm', center=0)
plt.title('Факторные нагрузки')
plt.show()

# Получение факторных оценок (scores)
factor_scores = fa.transform(X_fa_scaled)
factor_df = pd.DataFrame(factor_scores, columns=[f'Factor_{i+1}' for i in range(n_factors)])
print(f"\nФакторные оценки: {factor_df.shape}")

# === 5. КЛАСТЕРНЫЙ АНАЛИЗ НА ФАКТОРАХ ===
print("\n=== 5. Кластерный анализ на факторах ===")

# Определение оптимального числа кластеров
inertias = []
silhouettes = []
K_range = range(2, 10)
for k in K_range:
    kmeans = KMeans(n_clusters=k, random_state=42, n_init=10)
    kmeans.fit(factor_df)
    inertias.append(kmeans.inertia_)
    silhouettes.append(silhouette_score(factor_df, kmeans.labels_))

# График "локтя"
plt.figure(figsize=(12, 4))
plt.subplot(1, 2, 1)
plt.plot(K_range, inertias, 'bo-')
plt.xlabel('Число кластеров')
plt.ylabel('Inertia')
plt.title('Метод локтя')

plt.subplot(1, 2, 2)
plt.plot(K_range, silhouettes, 'ro-')
plt.xlabel('Число кластеров')
plt.ylabel('Silhouette Score')
plt.title('Silhouette Analysis')
plt.tight_layout()
plt.show()

# Выберем k=3 (можно адаптировать)
optimal_k = 3
kmeans_final = KMeans(n_clusters=optimal_k, random_state=42, n_init=10)
clusters = kmeans_final.fit_predict(factor_df)

# Визуализация кластеров (через PCA в 2D)
pca_vis = PCA(n_components=2)
factor_pca = pca_vis.fit_transform(factor_df)

plt.figure(figsize=(8, 6))
scatter = plt.scatter(factor_pca[:, 0], factor_pca[:, 1], c=clusters, cmap='tab10', s=50)
plt.xlabel(f'PC1 ({pca_vis.explained_variance_ratio_[0]:.1%} variance)')
plt.ylabel(f'PC2 ({pca_vis.explained_variance_ratio_[1]:.1%} variance)')
plt.title('Кластеры на факторных оценках (PCA проекция)')
plt.legend(*scatter.legend_elements(), title="Clusters")
plt.grid(True)
plt.show()

# Добавим кластеры в исходный датафрейм
df_encoded['cluster'] = clusters

# Анализ кластеров
print("\nСредние значения по кластерам (для исходных признаков):")
cluster_summary = df_encoded.groupby('cluster')[['alcohol', 'residual sugar', 'volatile acidity', 'quality']].mean()
print(cluster_summary.round(3))

print("\n=== АНАЛИЗ ЗАВЕРШЁН ===")