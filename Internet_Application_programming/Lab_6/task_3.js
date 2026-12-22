// #3.1
function area(a, b) {
    console.log("Площадь треугольника:", ((a * b) / 2));
}
// #3.2
function randomProduct() {
    const num1 = Math.floor(Math.random() * 51);
    const num2 = Math.floor(Math.random() * 51);
    let message = `Произведение случайных чисел ${num1} и ${num2} =`;
    console.log(message, num1 * num2);

}


//area(10, 5)
//randomProduct()
