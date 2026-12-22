if (!localStorage.getItem('initialized')) {
    localStorage.clear();
    localStorage.setItem('initialized', 'true');
}


const userInfo = document.getElementById('userInfo');
let userName = localStorage.getItem('userName');

if (!userName) {
    userName = prompt('Пожалуйста, представьтесь:');
    if (userName) {
        localStorage.setItem('userName', userName);
    } else {
        userName = 'Гость';
    }
}

if (userInfo) {
    userInfo.textContent = userName;
}



const themeToggle = document.getElementById('themeToggle');
let currentTheme = localStorage.getItem('theme') || 'light';

document.body.setAttribute('data-theme', currentTheme);

if (themeToggle) {
    themeToggle.addEventListener('click', () => {
        currentTheme = currentTheme === 'light' ? 'dark' : 'light';
        document.body.setAttribute('data-theme', currentTheme);
        localStorage.setItem('theme', currentTheme);
    });
}

const newButton = document.getElementById('newbutton');
let curButton = localStorage.getItem('button1') || '1';

document.body.setAttribute('button-theme1', curButton);

function updateThemeButtonText() {
    if (curButton === '1') {
        themeToggle.textContent = 'Change Theme';
    } else {
        themeToggle.textContent = 'Logo';
    }
}

updateThemeButtonText();

if (newButton) {
    newButton.addEventListener('click', () => {

        curButton = curButton === '1' ? '2' : '1';
        document.body.setAttribute('button-theme1', curButton);
        localStorage.setItem('button1', curButton);
        updateThemeButtonText();
    });
}




window.addEventListener('DOMContentLoaded', () => {
    const savedTheme = localStorage.getItem('theme');
    if (savedTheme) {
        document.body.setAttribute('data-theme', savedTheme);
    }


    if (window.location.pathname.includes('quiz.html')) {
        generateQuiz();

        const scrollToTopButton = document.getElementById('scrollToTop');
        if (scrollToTopButton) {
            window.addEventListener('scroll', () => {
                if (window.scrollY > 200) {
                    scrollToTopButton.classList.remove('hidden');
                } else {
                    scrollToTopButton.classList.add('hidden');
                }
            });

            scrollToTopButton.addEventListener('click', () => {
                window.scrollTo({
                    top: 0,
                    behavior: 'smooth'
                });
            });
        }
    }


});
const popup = document.getElementById('popup');
const closePopup = document.getElementById('closePopup');
const popupResults = document.getElementById('popupResults');

if (popup && closePopup && popupResults) {
    userInfo.addEventListener('click', togglePopup);

    function togglePopup() {
        const results = localStorage.getItem('quizResults');
        if (results) {
            popupResults.innerHTML = `<p>${results}</p>`;
        } else {
            popupResults.innerHTML = '<p>Вы еще не проходили тест.</p>';
        }
        popup.classList.toggle('hidden');
    }

    closePopup.addEventListener('click', () => popup.classList.add('hidden'));
    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && !popup.classList.contains('hidden')) {
            popup.classList.add('hidden');
        }
    });

    popup.addEventListener('click', (event) => {
        if (event.target === popup) {
            popup.classList.add('hidden');
        }
    });
}

const backButton = document.getElementById('backButton');
if (backButton) {
    backButton.addEventListener('click', () => {
        window.location.href = 'index.html';
    });
}

function generateQuiz() {
    const quizData = [
        { question: 'Какой метод используется для вывода данных в консоль?', options: ['console.log()', 'print()', 'log()', 'output()'], answer: 'console.log()' },
        { question: 'Что из себя представляет JavaScript?', options: ['Язык разметки', 'Язык программирования', 'Язык запросов', 'Язык стилей'], answer: 'Язык программирования' },
        { question: 'Как объявить переменную в JavaScript?', options: ['variable x;', 'var x;', 'let x;', 'const x;'], answer: 'let x;' },
        { question: 'Какой тип данных используется для хранения чисел?', options: ['string', 'number', 'integer', 'float'], answer: 'number' },
        { question: 'Как проверить тип данных в JavaScript?', options: ['typeof', 'typeOf', 'instanceof', 'checkType'], answer: 'typeof' },
        { question: 'Как создать массив в JavaScript?', options: ['new Array()', 'array[]', '[]', 'Array.create()'], answer: '[]' },
        { question: 'Какой метод используется для добавления элемента в конец массива?', options: ['push()', 'add()', 'append()', 'insert()'], answer: 'push()' },
        { question: 'Какой цикл используется для перебора объекта?', options: ['for', 'forEach', 'for...in', 'for...of'], answer: 'for...in' },
        { question: 'Как остановить выполнение цикла в JavaScript?', options: ['break', 'stop', 'exit', 'continue'], answer: 'break' },
        { question: 'Какой метод используется для удаления последнего элемента массива?', options: ['pop()', 'remove()', 'delete()', 'shift()'], answer: 'pop()' },
    ];

    const quizForm = document.getElementById('quizForm');
    const submitQuiz = document.getElementById('submitQuiz');
    const quizResults = document.getElementById('quizResults');

    function createQuestionBlock(q, index) {
        const questionBlock = document.createElement('div');
        questionBlock.classList.add('question-block');

        const questionTitle = document.createElement('h2');
        questionTitle.textContent = q.question;

        const optionsContainer = document.createElement('div');
        optionsContainer.classList.add('options-container');
        optionsContainer.innerHTML = q.options
            .map(option => `<label><input type="radio" name="q${index}" value="${option}"> ${option}</label>`)
            .join('<br>');

        questionBlock.appendChild(questionTitle);
        questionBlock.appendChild(optionsContainer);
        return questionBlock;
    }

    quizData.forEach((q, index) => {
        const questionBlock = createQuestionBlock(q, index);
        quizForm.appendChild(questionBlock);
    });

    let isQuizChecked = false;

    submitQuiz.addEventListener('click', () => {
        if (isQuizChecked) return;

        let score = 0;

        quizData.forEach((q, index) => {
            const selected = document.querySelector(`input[name="q${index}"]:checked`);
            const userAnswer = selected ? selected.value : 'Не отвечено';
            const isCorrect = userAnswer === q.answer;

            const resultBlock = document.createElement('div');
            resultBlock.classList.add('result-block');

            const resultTitle = document.createElement('h3');
            resultTitle.textContent = q.question;

            const resultDetails = document.createElement('p');
            resultDetails.textContent = `Ваш ответ: ${userAnswer} (${isCorrect ? 'Правильно' : 'Неправильно'})`;
            resultDetails.style.color = isCorrect ? 'green' : 'red';

            const correctAnswer = document.createElement('p');
            correctAnswer.textContent = `Правильный ответ: ${q.answer}`;
            correctAnswer.style.fontWeight = 'bold';

            resultBlock.appendChild(resultTitle);
            resultBlock.appendChild(resultDetails);
            resultBlock.appendChild(correctAnswer);

            quizForm.children[index].replaceWith(resultBlock);

            if (isCorrect) {
                score++;
            }
        });

        const resultsText = `Вы ответили правильно на ${score} из ${quizData.length} вопросов.`;
        localStorage.setItem('quizResults', resultsText);

        quizResults.innerHTML = `<p>${resultsText}</p>`;
        quizResults.classList.remove('hidden');

        submitQuiz.remove();

        const actionButtons = document.createElement('div');
        actionButtons.classList.add('action-buttons');

        const retryButton = document.createElement('button');
        retryButton.textContent = 'Пройти тест снова';
        retryButton.addEventListener('click', resetQuiz);

        const backButton = document.createElement('button');
        backButton.textContent = 'Вернуться на главную';
        backButton.addEventListener('click', () => {
            window.location.href = 'index.html';
        });

        actionButtons.appendChild(retryButton);
        actionButtons.appendChild(backButton);

        quizResults.after(actionButtons);

        isQuizChecked = true;
    });

    function resetQuiz() {
        quizForm.innerHTML = '';
        quizResults.innerHTML = '';
        quizResults.classList.add('hidden');

        const actionButtons = document.querySelector('.action-buttons');
        if (actionButtons) {
            actionButtons.remove();
        }

        const newSubmitQuiz = document.createElement('button');
        newSubmitQuiz.type = 'button';
        newSubmitQuiz.id = 'submitQuiz';
        newSubmitQuiz.textContent = 'Проверить ответы';
        quizResults.before(newSubmitQuiz);

        localStorage.removeItem('quizResults');

        window.scrollTo({
            top: 0,
            behavior: 'smooth'
        });

        generateQuiz();

        isQuizChecked = false;
    }
}