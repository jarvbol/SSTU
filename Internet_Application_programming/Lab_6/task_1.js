//№1

// #1.1
/*
- true + false = 1
- 12 / "6" = 2
- "number" + 15 + 3 = "number153"
- 15 + 3 + "number" = "18number"
- '1' > 'true' = false
- 'true' == true = false
- false == 'false' = false
- null == ''    = false
*/

const readline = require('readline');

// #1.2
function checkVariableType() {
    const rl = readline.createInterface({
        input: process.stdin,
        output: process.stdout
    });
    rl.question("Введите значение (число, строку или null): ", (input) => {
        if (input.trim() === "") {
            console.log("Вы ввели пустую строку.");
        } else if (!isNaN(input)) {
            console.log(`Вы ввели число: ${input}`);
        } else {
            console.log(`Вы ввели строку: ${input}`);
        }
        rl.close();
    });
}

// #1.3
function greetZodiacSign() {
    const rl = readline.createInterface({
        input: process.stdin,
        output: process.stdout
    });

    rl.question("Введите ваш знак зодиака: ", (zodiacSign) => {
        switch (zodiacSign.toLowerCase()) {
            case "овен":
                console.log("Привет, Овен! Ты энергичный и целеустремленный!");
                break;
            case "телец":
                console.log("Привет, Телец! Ты надежный и практичный!");
                break;
            case "близнецы":
                console.log("Привет, Близнецы! Ты общительный и любопытный!");
                break;
            default:
                console.log("Тебя нет в системе. Иди своей дорогой, сталкер.");
        }
        rl.close();
    });
}

// #1.4
function sumNumbers() {
    const rl = readline.createInterface({
        input: process.stdin,
        output: process.stdout
    });

    const askForNumber = () => {
        rl.question("Введите число n (положительное целое число): ", (input) => {
            let n = parseInt(input);

            if (isNaN(n) || n <= 0) {
                console.log("Ошибка: Введите корректное положительное число.");
                askForNumber();
                return;
            }

            calculateSum(n);

            rl.close();
        });
    };

    function calculateSum(n) {
        let sumFor = 0;
        for (let i = 1; i <= n; i++) {
            sumFor += i;
        }
        console.log(`Сумма через for: ${sumFor}`);

        let sumWhile = 0;
        let j = 1;
        while (j <= n) {
            sumWhile += j;
            j++;
        }
        console.log(`Сумма через while: ${sumWhile}`);

        let sumDoWhile = 0;
        let k = 1;
        do {
            sumDoWhile += k;
            k++;
        } while (k <= n);
        console.log(`Сумма через do...while: ${sumDoWhile}`);
    }
    askForNumber();
}

// #1.5
function checkEvenOdd() {
    for (let i = 0; i <= 15; i++) {
        if (i % 2 === 0) {
            console.log(`${i} - четное`);
        } else {
            console.log(`${i} - нечетное`);
        }
    }
}

// #1.6
function requestNumberGreaterThanFive() {
    const rl = readline.createInterface({
        input: process.stdin,
        output: process.stdout
    });

    const askForNumber = () => {
        rl.question("Введите число больше 5: ", (input) => {
            let number = parseInt(input);

            if (isNaN(number)) {
                console.log("Введите корректное число.");
                askForNumber();
            } else if (number > 5) {
                console.log(`Поздравляем! Вы ввели число ${number}, которое больше 5.`);
                rl.close();
            } else {
                console.log("Число должно быть больше 5. Попробуйте снова.");
                askForNumber();
            }
        });
    };

    askForNumber();
}

// #1.7
function printPyramid(height) {
    if (typeof height !== "number" || height <= 0 || !Number.isInteger(height)) {
        console.log("Ошибка: Высота пирамиды должна быть положительным целым числом.");
        return;
    }

    for (let i = 1; i <= height; i++) {
        console.log("*".repeat(i));
    }
}
//checkVariableType()
//greetZodiacSign()
//sumNumbers()
//checkEvenOdd()
//requestNumberGreaterThanFive()
//printPyramid(5)