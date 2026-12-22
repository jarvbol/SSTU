// #2.1
function workWithArray() {
    let array1 = [1, 2, 3, 4, 5, 17, 9];
    let array2 = new Array(6, 7, 8, 9, 13, 10);
    let array3 = Array.of(11, 12, 13, 14, 15, "pohui");

    let array = array3;

    console.log("Пятый элемент массива:", array[4]);

    array[4] = "new value";
    console.log("Пятый элемент после изменения:", array[4]);

    console.log("Длина массива:", array.length);

    console.log("Вывод элементов массива через цикл for:");
    for (let i = 0; i < array.length; i++) {
        console.log(array[i]);
    }

    console.log("Вывод элементов массива через forEach:");
    array.forEach((element) => console.log(element));
}

// #2.2
const readline = require('readline');

function arrayOperations() {
    const rl = readline.createInterface({
        input: process.stdin,
        output: process.stdout
    });

    let array = [1, 2, 3, 4, 5];

    function askQuestion(question) {
        return new Promise((resolve) => {
            rl.question(question, (input) => resolve(input));
        });
    }

    async function run() {
        while (true) {
            console.log("\nВыберите операцию:");
            console.log("1 - Добавить элемент в начало массива");
            console.log("2 - Добавить элемент в конец массива");
            console.log("3 - Удалить первый элемент");
            console.log("4 - Удалить последний элемент");
            console.log("5 - Добавить элемент по индексу");
            console.log("6 - Удалить элемент по индексу");
            console.log("7 - Изменить элемент по индексу");
            console.log("8 - Вывести массив");
            console.log("9 - Завершить программу");

            let choice = await askQuestion("Введите номер операции: ");

            switch (choice) {
                case "1": {
                    let element = await askQuestion("Введите элемент для добавления в начало: ");
                    array.unshift(element);
                    console.log(`Элемент "${element}" добавлен в начало.`);
                    break;
                }
                case "2": {
                    let element = await askQuestion("Введите элемент для добавления в конец: ");
                    array.push(element);
                    console.log(`Элемент "${element}" добавлен в конец.`);
                    break;
                }
                case "3": {
                    let removed = array.shift();
                    console.log(`Первый элемент "${removed}" удален.`);
                    break;
                }
                case "4": {
                    let removed = array.pop();
                    console.log(`Последний элемент "${removed}" удален.`);
                    break;
                }
                case "5": {
                    let index = parseInt(await askQuestion("Введите индекс для добавления: "));
                    let element = await askQuestion("Введите элемент для добавления: ");
                    if (isNaN(index) || index < 0 || index > array.length) {
                        console.log("Ошибка: Некорректный индекс.");
                    } else {
                        array.splice(index, 0, element);
                        console.log(`Элемент "${element}" добавлен по индексу ${index}.`);
                    }
                    break;
                }
                case "6": {
                    let index = parseInt(await askQuestion("Введите индекс для удаления: "));
                    if (isNaN(index) || index < 0 || index >= array.length) {
                        console.log("Ошибка: Некорректный индекс.");
                    } else {
                        let removed = array.splice(index, 1);
                        console.log(`Элемент "${removed}" удален по индексу ${index}.`);
                    }
                    break;
                }
                case "7": {
                    let index = parseInt(await askQuestion("Введите индекс для изменения: "));
                    let element = await askQuestion("Введите новое значение: ");
                    if (isNaN(index) || index < 0 || index >= array.length) {
                        console.log("Ошибка: Некорректный индекс.");
                    } else {
                        array[index] = element;
                        console.log(`Элемент по индексу ${index} изменен на "${element}".`);
                    }
                    break;
                }
                case "8": {
                    console.log("Текущий массив:", array);
                    break;
                }
                case "9": {
                    console.log("Программа завершена.");
                    rl.close();
                    return;
                }
                default: {
                    console.log("Ошибка: Некорректный выбор.");
                }
            }
        }
    }

    run();
}

//workWithArray()
arrayOperations()