def main():
    try:
        numbers = [1, 2, 3]
        print(numbers[10])
    except IndexError as e:
        print(f"Array index out of bounds: {str(e)}")

    try:
        obj = None
        print(obj.name)
    except AttributeError as e:
        print(f"Null pointer found: {str(e)}")
    except Exception as e:
        print(f"General error: {str(e)}")
    finally:
        print("This will always execute")

    try:
        a = 10
        b = 0
        print(a // b)
    except ZeroDivisionError:
        print("Cannot divide by zero!")

if __name__ == "__main__":
    main()
